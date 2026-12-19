"""Keep the original filename for bookmarks, with S01 help-only contents."""
if __package__:
    from .offline import ROOT, export_help
else:
    from offline import ROOT, export_help

OUTPUT = ROOT / "output" / "床边顾问-点选体验.html"


def build():
    return export_help(OUTPUT)


if __name__ == "__main__":
    print(build().relative_to(ROOT))
