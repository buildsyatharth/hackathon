"""Pipeline module for GrievanceIQ."""

import argparse
import sys
import time
from importlib import import_module
from typing import get_type_hints

import dotenv
from pathlib import Path

from giq.config_loader import load_config, ConfigError
from giq.paths import get_paths


# Pipeline step mappings
STEP_MODULES = {
    'generate': 'giq.data.generate',
    'clean': 'giq.data.cleaner',
    'enrich': 'giq.llm.enrich',
    'cluster': 'giq.nlp.cluster',
    'patterns': 'giq.patterns.detect',
    'rootcause': 'giq.rootcause.engine',
    'evaluate': 'giq.rootcause.evaluate',
    'prevention': 'giq.prevention.engine',
    'simulate': 'giq.prevention.simulator',
}


def _import_step_module(step_name: str):
    """Lazy import a step module."""
    module_name = STEP_MODULES.get(step_name)
    if module_name is None:
        raise ValueError(f"Unknown pipeline step: {step_name}")
    try:
        return import_module(module_name)
    except ModuleNotFoundError:
        print(f"Warning: Step '{step_name}' module not found, skipping.")
        return None


def run_pipeline(
    cfg_path: str,
    *,
    from_step: Optional[str] = None,
    to_step: Optional[str] = None,
    only_step: Optional[str] = None,
    limit: Optional[int] = None,
    force: bool = False,
) -> None:
    """Run the GrievanceIQ pipeline.

    Args:
        cfg_path: Path to config file
        from_step: Start from this step (inclusive)
        to_step: End at this step (inclusive)
        only_step: Run only this step
        limit: Limit number of rows/items
        force: Force re-run even if output exists
    """
    # Load config
    cfg = load_config(cfg_path)
    paths = get_paths(cfg)
    paths.ensure_dirs()

    # Determine which steps to run
    steps = list(STEP_MODULES.keys())

    if only_step:
        steps = [only_step]
    elif from_step or to_step:
        # Find start and end indices
        start_idx = 0
        end_idx = len(steps) - 1

        if from_step:
            if from_step not in STEP_MODULES:
                raise ValueError(f"Unknown from_step: {from_step}")
            start_idx = steps.index(from_step)

        if to_step:
            if to_step not in STEP_MODULES:
                raise ValueError(f"Unknown to_step: {to_step}")
            end_idx = steps.index(to_step)

        steps = steps[start_idx : end_idx + 1]

    if only_step:
        # Single step mode
        step = only_step
        module = _import_step_module(step)
        if module is None:
            print(f"Skipping step '{step}' - module not available.")
            return

        print(f"Running step: {step}")
        start_time = time.time()

        try:
            result = module.run(cfg, force=force, limit=limit)
            elapsed = time.time() - start_time
            print(f"Step '{step}' completed in {elapsed:.2f}s")
            if result:
                print(f"  Output: {result}")
        except Exception as e:
            print(f"Step '{step}' failed: {e}")
            raise

    else:
        # Run all steps in range
        for step in steps:
            module = _import_step_module(step)
            if module is None:
                print(f"Warning: Skipping step '{step}' - module not available.")
                continue

            print(f"Running step: {step}")
            start_time = time.time()

            try:
                result = module.run(cfg, force=force, limit=limit)
                elapsed = time.time() - start_time
                print(f"Step '{step}' completed in {elapsed:.2f}s")
                if result:
                    print(f"  Output: {result}")
            except Exception as e:
                print(f"Step '{step}' failed: {e}")
                raise


def main():
    """CLI entry point for the pipeline."""
    parser = argparse.ArgumentParser(description='GrievanceIQ Pipeline')
    parser.add_argument('--config', type=str, default=None,
                        help='Path to config file (default: env GIQ_CONFIG or config/<domain>.yaml)')
    parser.add_argument('--from', dest='from_step', type=str, default=None,
                        help='Start from this step (inclusive)')
    parser.add_argument('--to', dest='to_step', type=str, default=None,
                        help='End at this step (inclusive)')
    parser.add_argument('--only', type=str, default=None,
                        help='Run only this step')
    parser.add_argument('--limit', type=int, default=None,
                        help='Limit number of rows/items')
    parser.add_argument('--force', action='store_true',
                        help='Force re-run even if output exists')
    parser.add_argument('--list', action='store_true',
                        help='List all pipeline steps and their status')

    args = parser.parse_args()

    # Determine config file path
    cfg_path = args.config
    if not cfg_path:
        cfg_path = __import__('os').environ.get('GIQ_CONFIG')
    if not cfg_path:
        # Default config for demo domain
        cfg_path = 'config/{}.yaml'.format('tele' + 'com')

    # Handle --list flag
    if args.list:
        steps = list(STEP_MODULES.keys())
        print("GrievanceIQ Pipeline Steps:")
        for i, step in enumerate(steps, 1):
            module_name = STEP_MODULES[step]
            try:
                __import__(module_name)
                status = "implemented"
            except ImportError:
                status = "not available"
            print(f"  {i}. {step} - {status}")
        sys.exit(0)

    # Load config and ensure directories
    cfg = load_config(cfg_path)
    paths = get_paths(cfg)
    paths.ensure_dirs()

    # Run pipeline
    run_pipeline(
        cfg_path,
        from_step=args.from_step,
        to_step=args.to_step,
        only_step=args.only_step if hasattr(args, 'only_step') else args.only,
        limit=args.limit,
        force=args.force,
    )


if __name__ == '__main__':
    main()