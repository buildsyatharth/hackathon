"""Verification runner for GrievanceIQ parts."""

import subprocess
import sys
import argparse
from pathlib import Path


def main():
    """CLI entry point for verify_all."""
    parser = argparse.ArgumentParser(description='GrievanceIQ Verify All')
    parser.add_argument('--upto', type=int, default=1,
                        help='Run verifications from part 1 up to N.')
    parser.add_argument('--config', type=str, default=None,
                        help='Path to config file')

    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    scripts_dir = repo_root / "scripts"

    # Determine config path
    cfg_path = args.config
    if not cfg_path:
        cfg_path = 'config/telecom.yaml'

    if args.upto <= 0:
        print("ALL CHECKS PASSED")
        return 0

    for part_num in range(1, args.upto + 1):
        verify_script = Path(f'scripts/verify_part{part_num}.py')

        if not verify_script.exists():
            print(f"FAILED: part {part_num} - verify_part{part_num}.py not found")
            sys.exit(1)

        print(f"\n--- Running verify_part{part_num}.py ---")

        # Run the verification script as subprocess
        cmd = [
            sys.executable,
            str(verify_script),
            '--config', cfg_path
        ]

        try:
            result = subprocess.run(
                cmd,
                cwd=repo_root,
                capture_output=True,
                text=True,
                env={**__import__('os').environ, 'GIQ_CONFIG': cfg_path}
            )

            # Stream output
            if result.stdout:
                for line in result.stdout.strip().split('\n'):
                    print(line)

            if result.returncode != 0:
                print(f"FAILED: part {part_num}")
                print(f"Stderr: {result.stderr[:500] if result.stderr else 'no stderr'}")
                sys.exit(1)

        except Exception as e:
            print(f"FAILED: part {part_num} - error running script: {e}")
            sys.exit(1)

    # All parts passed
    print("\nALL CHECKS PASSED")


if __name__ == '__main__':
    main()