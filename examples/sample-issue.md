Title: CLI crashes when config file is empty

Steps: create an empty config.toml, run `app start`.
Expected: defaults are used. Actual: traceback, exit code 1.
Version: 0.4.2, Python 3.11, Linux.
