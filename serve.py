"""PLE v1 entry point. Only the evaluator may execute commands."""
import taskbridge
from harness import solve

if __name__ == "__main__":
    taskbridge.run(solve)
