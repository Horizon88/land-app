// Firebase's picks listener supplies snapshots. Write only a single research
// child, never replace the picks book or seed a room from private device data.
export function researchStore(subscribe, changed) {
  let scope,
    ref,
    state,
    key,
    ready,
    readFailed,
    warning = "",
    generation = 0;
  const sending = new Set();
  function save() {
    try {
      localStorage.setItem(key, JSON.stringify(state));
    } catch {
      warning = "Device storage unavailable";
    }
  }
  async function send(id) {
    if (!ready || !ref || sending.has(id)) return;
    const edit = state.pending[id],
      session = generation;
    sending.add(id);
    try {
      await ref.child("research").child(id).set(edit);
      if (session !== generation) return;
      if (state.pending[id] === edit) delete state.pending[id];
      save();
    } catch {
      if (session === generation)
        warning = "Sync failed · saved locally, reload to retry";
    } finally {
      if (session === generation) {
        sending.delete(id);
        if (Object.hasOwn(state.pending, id) && state.pending[id] !== edit)
          send(id);
        changed();
      }
    }
  }
  subscribe((room, status, remote, target) => {
    const switched = scope !== room || ref !== target;
    if (switched) {
      generation++;
      sending.clear();
      scope = room;
      ref = target;
      warning = "";
      key = "snowrecon_research_v1" + (room ? ":" + room : "");
      state = { picks: {}, pending: {} };
      try {
        const saved = JSON.parse(localStorage.getItem(key));
        if (saved?.picks && saved.pending) state = saved;
      } catch {
        warning = "Device storage unavailable";
      }
    }
    const initial = switched || !ready;
    readFailed = status === "failed";
    ready = !room || status === "ready";
    if (room && ready) {
      state.picks = { ...remote };
      for (const [id, value] of Object.entries(state.pending)) {
        if (value) state.picks[id] = value;
        else delete state.picks[id];
        if (initial) send(id);
      }
      save();
    }
    changed();
  });
  return {
    get picks() {
      return state.picks;
    },
    get scope() {
      return scope;
    },
    get ready() {
      return ready;
    },
    get message() {
      if (readFailed) return "Room picks could not load · reconnect Sync to retry";
      return (
        warning ||
        (!scope
          ? "On this device"
          : !ready
            ? "Waiting for room picks"
            : Object.keys(state.pending).length
              ? "Sync pending"
              : "Synced to room")
      );
    },
    update(id, value) {
      if (!ready) return;
      if (value) state.picks[id] = value;
      else delete state.picks[id];
      if (scope) state.pending[id] = value;
      save();
      if (scope) send(id);
      changed();
    },
  };
}
