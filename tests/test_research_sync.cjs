const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");

test("Room picks are independent per plot, isolated from private lists and retried after denial", async () => {
  const src = fs.readFileSync("docs/research_store.js", "utf8");
  const { researchStore } = await import(
    "data:text/javascript;base64," + Buffer.from(src).toString("base64")
  );
  const disk = new Map();
  global.localStorage = {
    getItem: (k) => disk.get(k),
    setItem: (k, v) => disk.set(k, v),
  };
  const tick = () => new Promise((resolve) => setImmediate(resolve));
  const peers = [],
    rooms = {},
    writes = [];
  let denied = false;
  function connect(room) {
    const data = (rooms[room] ??= {});
    function ref(path) {
      return {
        child: (key) => ref([...path, key]),
        async set(value) {
          if (denied) throw Error("permission denied");
          assert.equal(path[0], "research");
          assert.equal(path.length, 2);
          writes.push(path[1]);
          if (value) data[path[1]] = value;
          else delete data[path[1]];
          peers.filter((p) => p.room === room).forEach((p) => p.refresh());
        },
      };
    }
    let receive;
    const store = researchStore(
      (cb) => (receive = cb),
      () => {},
    );
    const picks = ref([]);
    const peer = { room, refresh: () => receive(room, "ready", data, picks) };
    peer.refresh();
    peers.push(peer);
    return store;
  }
  const local = researchStore(
    (cb) => cb("", null, null, null),
    () => {},
  );
  local.update("private", { note: "device only" });
  const a = connect("A"),
    b = connect("A"),
    c = connect("B");
  assert.deepEqual(a.picks, {});
  a.update("a", { note: "first" });
  b.update("b", { note: "keep" });
  a.update("a", { note: "last" });
  await tick();
  assert.deepEqual(b.picks, { a: { note: "last" }, b: { note: "keep" } });
  b.update("a", null);
  await tick();
  assert.deepEqual(a.picks, { b: { note: "keep" } });
  assert.deepEqual(c.picks, {});
  denied = true;
  a.update("c", { note: "pending" });
  await tick();
  assert.match(a.message, /Sync failed/);
  denied = false;
  connect("A");
  await tick();
  assert.equal(b.picks.c.note, "pending");
  assert.ok(!writes.includes("private"));
  const blocked = researchStore(cb => cb("D", "failed", null, null), () => {});
  assert.match(blocked.message, /could not load/);
  blocked.update("x", {note:"unread room"});
  assert.deepEqual(blocked.picks, {});
});
