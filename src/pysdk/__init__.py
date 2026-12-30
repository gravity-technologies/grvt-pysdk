import warnings

warnings.warn(
    "grvt-pysdk is deprecated and will no longer receive updates. Please migrate to "
    "the new GRVT SDK (`pip install grvt`) or CCXT; the migration guide is at "
    "https://developers.grvt.io/guides/migrating. If grvt-pysdk was installed as a "
    "dependency of another package, please let that package's maintainers know. "
    "Thank you!",
    FutureWarning,
    stacklevel=2,
)
