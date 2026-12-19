"""The isolated branch does not generate old deployments or action catalogs."""
import sys


if __name__ == "__main__":
    print("NO-GO: old distribution retired. Review deploy.qa_retirement offline.", file=sys.stderr)
    raise SystemExit(78)
