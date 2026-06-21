"""支持 `python -m mg` 启动."""

# noqa: A-G01 (god module by design)
# noqa: S-H01 (CLI entry, not a daemon)


from mg.cli import run

if __name__ == "__main__":
    run()
