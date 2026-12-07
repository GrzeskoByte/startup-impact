import QtQuick
import Quickshell.Io

// Talks to omastart-helper. One helper process at a time; requests queue.
Item {
  id: root
  visible: false

  readonly property string helperPath: Qt.resolvedUrl("omastart-helper").toString().replace(/^file:\/\//, "")

  property var items: []
  property bool loaded: false
  property bool measured: false
  property real measuredAtS: 0
  property string lastError: ""
  property var busy: ({})

  readonly property int enabledCount: items.filter(function (i) {
    return i.enabled
  }).length
  readonly property int highCount: items.filter(function (i) {
    return i.enabled && i.impact && i.impact.level === "high"
  }).length

  property var _queue: []
  property var _current: null
  property bool _timedOut: false

  function refresh() {
    enqueue({
      args: ["list"],
      kind: "list"
    })
  }

  function setEnabled(id, on) {
    markBusy(id, true)
    enqueue({
      args: ["set", id, on ? "on" : "off"],
      kind: "set",
      id: id
    })
  }

  function stopNow(id) {
    markBusy(id, true)
    enqueue({
      args: ["run", id, "stop"],
      kind: "run",
      id: id
    })
  }

  function snapshot() {
    enqueue({
      args: ["snapshot"],
      kind: "snapshot"
    })
  }

  function markBusy(id, on) {
    var next = Object.assign({}, busy)
    if (on)
      next[id] = true
    else
      delete next[id]
    busy = next
  }

  function enqueue(job) {
    _queue = _queue.concat([job])
    _next()
  }

  function _next() {
    if (_current || _queue.length === 0)
      return
    _current = _queue[0]
    _queue = _queue.slice(1)
    _timedOut = false
    proc.command = ["/usr/bin/python3", "-I", helperPath].concat(_current.args)
    proc.running = true
    deadline.restart()
  }

  function _finish(text) {
    deadline.stop()
    var job = _current
    if (!job)
      return
    var result = null
    if (_timedOut)
      result = {
        ok: false,
        error: "helper timed out"
      }
    else
      try {
        result = JSON.parse(String(text || "").trim())
      } catch (e) {
        result = {
          ok: false,
          error: "bad helper output"
        }
      }
    if (!result || typeof result !== "object")
      result = {
        ok: false,
        error: "bad helper output"
      }

    if (job.kind === "list" && result.ok && Array.isArray(result.items)) {
      items = result.items.slice(0, 300)
      measured = !!(result.session && result.session.snapshot)
      measuredAtS = result.session && result.session.takenAtS ? Number(result.session.takenAtS) : 0
      loaded = true
    } else if (!result.ok) {
      lastError = String(result.error || "unknown error").substring(0, 160)
    }

    if (job.id)
      markBusy(job.id, false)
    _current = null
    // Anything that changed state, or a fresh snapshot, needs a new list.
    if (job.kind !== "list" && result.ok && !(job.kind === "snapshot" && result.skipped))
      refresh()
    else if (job.kind === "set" && !result.ok)
      refresh()
    _next()
  }

  Process {
    id: proc
    running: false
    stdout: StdioCollector {
      id: out
      waitForEnd: true
    }
    onExited: root._finish(out.text)
  }

  // The helper stops itself after 20 s; this is the backstop if it cannot.
  Timer {
    id: deadline
    interval: 30000
    repeat: false
    onTriggered: {
      if (!proc.running)
        return
      root._timedOut = true
      proc.running = false
    }
  }

  // Record startup cost once, while the session is still young. The helper
  // decides whether this login is inside its measuring window.
  Timer {
    interval: 40000
    running: true
    repeat: false
    onTriggered: root.snapshot()
  }

  Component.onCompleted: refresh()
}
