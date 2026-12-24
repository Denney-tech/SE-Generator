"""The names the C# port gives its comparison files (src/SEGenerator/Cli.cs, FileName)."""
import hashlib
import re


def file_name(src, end=".analysis.json"):
    """What `analyse` writes for a source; `model` writes ".json"."""
    return re.sub("[^A-Za-z0-9]+", "_", src)[-40:].strip("_") + "-" + hashlib.sha1(src.encode("utf-8")).hexdigest()[:12] + end
