"""Pin additional public evidence, once per URL across all five lanes."""

from snowrecon_b71_r15_native import *
import snowrecon_b71_r14_sources as source
from urllib.parse import urldefrag


def get15(items):
    source.public = W / "public"
    source.public.mkdir(exist_ok=True)
    source.manifest = source.public / "log.json"
    source.log = read(source.manifest) if source.manifest.exists() else []
    source.seen.update(x["url"] for x in fourteen()["public"] + source.log)
    source.seen = {urldefrag(u)[0].rstrip("/") for u in source.seen}
    for name, url in items:
        clean = urldefrag(url)[0].rstrip("/")
        if clean not in source.seen:
            source.get(name, url)
            source.seen.add(clean)


if __name__ == "__main__":
    get15([s.split("=", 1) for s in sys.argv[1:]])
