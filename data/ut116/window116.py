from control116 import *
import replay115

if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard), patch.object(
        replay115, "save", put
    ):
        replay115.prepare()
        assert load116("native") == prior("native")
        assert load116("lots") == prior("lots")
