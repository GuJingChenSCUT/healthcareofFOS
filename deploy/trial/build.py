"""The old public packaging target cannot be built on this branch."""
if __name__ == "__main__":
    raise SystemExit("NO-GO. Use python -m deploy.qa_bundle for the isolated evaluation build.")
