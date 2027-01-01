from refs101 import *
from bs4 import BeautifulSoup
from urllib.parse import urljoin
import sys


def inspect(url):
    try:
        r = edges.get(
            url,
            **({"headers": {"Range": "bytes=0-1023"}} if url.endswith("zip") else {})
        )
        soup = BeautifulSoup(r.content, "html.parser")
        links = sorted(
            set(
                urljoin(r.url, a["href"])
                for a in soup.select("a[href]")
                if re.search(
                    "road|winter|public.work|snow|agenda|minutes|commission|council|maintenance",
                    a.get_text(" ", strip=True) + " " + a["href"],
                    re.I,
                )
            )
        )
        print(url, r.status_code, links[:22], flush=True)
        return dict(page=url, status=r.status_code)
    except Exception as e:
        print(url, status(e), flush=True)
        return dict(page=url, status=status(e))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded), ThreadPoolExecutor(
        4
    ) as pool:
        rows = list(pool.map(inspect, sys.argv[1:]))
        write(W / "pages", (read(W / "pages") if (W / "pages").exists() else []) + rows)
