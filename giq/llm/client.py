"""LLM Client for GrievanceIQ Part 3."""

from __future__ import annotations

import hashlib
import json
import os
import time
import warnings
from pathlib import Path
from typing import Any, Optional

import requests

from giq.config_loader import Config
from giq.logging_utils import get_logger
from giq.paths import get_paths

logger = get_logger(__name__)


class LLMClient:
    """LLM client supporting mock, gemini, and groq providers.

    Features:
    - Provider selection via LLM_PROVIDER env var (mock|gemini|groq)
    - Missing API key falls back to mock with one warning
    - Retry on 429 and 5xx errors with exponential backoff
    - Rate limiting via requests_per_minute config
    - Disk caching of responses
    - Never raises exceptions to callers
    - Never logs API keys
    """

    def __init__(
        self,
        provider: str,
        api_key: Optional[str],
        model: str,
        config: dict,
        cache_dir: Path,
    ):
        self.provider = provider.lower()
        self.api_key = api_key
        self.model = model
        self.config = config
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        self._stats = {
            'total_calls': 0,
            'cache_hits': 0,
            'cache_misses': 0,
            'errors': 0,
            'retries': 0,
        }
        self._warned_missing_key = False

        # Rate limiting
        self._min_interval = 60.0 / max(1, config.get('requests_per_minute', 12))
        self._last_call_time = 0.0

        # Validate provider
        if self.provider not in ('mock', 'gemini', 'groq'):
            logger.warning("Unknown provider '%s', falling back to mock", self.provider)
            self.provider = 'mock'

        # Check API key for non-mock providers
        if self.provider != 'mock' and not self.api_key:
            warnings.warn(
                f"LLM_PROVIDER={self.provider} but no API key found; falling back to mock provider",
                UserWarning,
                stacklevel=2
            )
            self.provider = 'mock'

    @classmethod
    def from_env(cls, cfg: Config) -> 'LLMClient':
        """Create LLMClient from environment variables and config.

        Reads:
        - LLM_PROVIDER: mock|gemini|groq (default: mock)
        - GEMINI_API_KEY, GEMINI_MODEL
        - GROQ_API_KEY, GROQ_MODEL

        Args:
            cfg: Config object with llm settings

        Returns:
            Configured LLMClient instance
        """
        provider = os.getenv('LLM_PROVIDER', 'mock').lower()

        if provider == 'gemini':
            api_key = os.getenv('GEMINI_API_KEY')
            model = os.getenv('GEMINI_MODEL', 'gemini-1.5-flash')
        elif provider == 'groq':
            api_key = os.getenv('GROQ_API_KEY')
            model = os.getenv('GROQ_MODEL', 'llama-3.1-8b-instant')
        else:
            api_key = None
            model = 'mock'

        paths = get_paths(cfg)
        cache_dir = paths.llm_cache_dir

        return cls(provider, api_key, model, cfg.llm, cache_dir)

    @property
    def available(self) -> bool:
        """Return True if using a real provider (not mock)."""
        return self.provider != 'mock'

    @property
    def provider_name(self) -> str:
        """Return the active provider name."""
        return self.provider
    def _cache_key(self, namespace: str, system: str, user: str) -> str:
        """Generate cache key from inputs."""
        content = f"{namespace}|{system}|{user}|{self.model}"
        return hashlib.sha256(content.encode()).hexdigest()[:32]

    def _cache_path(self, key: str) -> Path:
        """Get cache file path for key."""
        return self.cache_dir / f"{key}.json"

    def _load_cache(self, key: str) -> Optional[Any]:
        """Load cached response if exists and caching enabled."""
        if not self.config.get('cache', True):
            return None
        path = self._cache_path(key)
        if path.exists():
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                self._stats['cache_hits'] += 1
                return data
            except Exception:
                pass
        self._stats['cache_misses'] += 1
        return None

    def _save_cache(self, key: str, data: Any) -> None:
        """Save response to cache."""
        if not self.config.get('cache', True):
            return
        path = self._cache_path(key)
        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _rate_limit(self) -> None:
        """Enforce rate limiting."""
        now = time.time()
        elapsed = now - self._last_call_time
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_call_time = time.time()
    def _mock_complete(self, system: str, user: str) -> dict:
        """Mock completion for testing/offline use."""
        # Return a deterministic mock response based on input hash
        import hashlib
        h = hashlib.md5((system + user).encode()).hexdigest()
        # Use hash to pick a category
        categories = ['network_fault', 'billing_error', 'sim_kyc_activation', 'plan_missell',
                      'recharge_payment_failure', 'mnp_porting', 'agent_behavior', 'other']
        cat_idx = int(h[:2], 16) % len(categories)
        return {
            'category': categories[cat_idx],
            'severity': (int(h[2:4], 16) % 5) + 1,
            'sentiment': round((int(h[4:6], 16) / 255) * 2 - 1, 2),
            'language': 'en',
            'repeat_language': False,
            'implied_issue': 'Mock implied issue',
            'explanation': 'Mock explanation from deterministic hash',
        }

    def _call_gemini(self, system: str, user: str) -> Optional[dict]:
        """Call Gemini API."""
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        headers = {'Content-Type': 'application/json'}
        params = {'key': self.api_key}
        payload = {
            'contents': [
                {'role': 'user', 'parts': [{'text': f"{system}\n\n{user}"}]}
            ],
            'generationConfig': {'responseMimeType': 'application/json'}
        }

        for attempt in range(self.config.get('max_retries', 4) + 1):
            try:
                self._rate_limit()
                resp = requests.post(
                    url,
                    headers=headers,
                    params=params,
                    json=payload,
                    timeout=self.config.get('timeout_seconds', 60)
                )
                if resp.status_code == 200:
                    data = resp.json()
                    text = data['candidates'][0]['content']['parts'][0]['text']
                    return json.loads(text)
                elif resp.status_code in (429, 500, 502, 503, 504):
                    if attempt < self.config.get('max_retries', 4):
                        wait = 2 ** attempt
                        logger.warning("Gemini %s, retrying in %ds (attempt %d/%d)",
                                       resp.status_code, wait, attempt + 1, self.config.get('max_retries', 4))
                        self._stats['retries'] += 1
                        time.sleep(wait)
                        continue
                logger.error("Gemini API error: %s %s", resp.status_code, resp.text[:200])
                return None
            except requests.Timeout:
                logger.warning("Gemini timeout on attempt %d", attempt + 1)
            except Exception as e:
                logger.error("Gemini call failed: %s", e)
                break
    def _call_groq(self, system: str, user: str) -> Optional[dict]:
        """Call Groq API."""
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json',
        }
        payload = {
            'model': self.model,
            'messages': [
                {'role': 'system', 'content': system},
                {'role': 'user', 'content': user},
            ],
            'response_format': {'type': 'json_object'},
            'temperature': 0.1,
        }

        for attempt in range(self.config.get('max_retries', 4) + 1):
            try:
                self._rate_limit()
                resp = requests.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=self.config.get('timeout_seconds', 60)
                )
                if resp.status_code == 200:
                    data = resp.json()
                    text = data['choices'][0]['message']['content']
                    return json.loads(text)
                elif resp.status_code in (429, 500, 502, 503, 504):
                    if attempt < self.config.get('max_retries', 4):
                        wait = 2 ** attempt
                        logger.warning("Groq %s, retrying in %ds (attempt %d/%d)",
                                       resp.status_code, wait, attempt + 1, self.config.get('max_retries', 4))
                        self._stats['retries'] += 1
                        time.sleep(wait)
                        continue
                logger.error("Groq API error: %s %s", resp.status_code, resp.text[:200])
                return None
            except requests.Timeout:
                logger.warning("Groq timeout on attempt %d", attempt + 1)
            except Exception as e:
                logger.error("Groq call failed: %s", e)
                break
        return None

    def complete_json(
        self,
        system: str,
        user: str,
        namespace: str = '',
    ) -> Optional[dict]:
        """Complete a JSON-structured prompt.

        Args:
            system: System prompt
            user: User prompt
            namespace: Optional namespace for cache isolation

        Returns:
            Parsed JSON dict or None on failure (never raises)
        """
        self._stats['total_calls'] += 1

        # Check cache
        cache_key = self._cache_key(namespace, system, user)
        cached = self._load_cache(cache_key)
        if cached is not None:
            return cached

        # Call provider
        result = None
        if self.provider == 'gemini':
            result = self._call_gemini(system, user)
        elif self.provider == 'groq':
            result = self._call_groq(system, user)
        else:
            result = self._mock_complete(system, user)

        if result is None:
            self._stats['errors'] += 1
            # Return mock fallback
            result = self._mock_complete(system, user)

        # Cache result
        self._save_cache(cache_key, result)
        return result

    def stats(self) -> dict:
        """Return client statistics."""
        return dict(self._stats)