import { useEffect, useRef, useState } from "react";
import cytoscape from "cytoscape";

const API = "";
const WS_PROTO = window.location.protocol === "https:" ? "wss:" : "ws:";
const WS_URL = `${WS_PROTO}//${window.location.host}/ws/wfg`;

const SAMPLE_CODE = `def transfer_ab(lock_a, lock_b):
    with lock_a:
        with lock_b:
            pass

def transfer_ba(lock_a, lock_b):
    with lock_b:
        with lock_a:
            pass
`;

const SAMPLE_BANKER = JSON.stringify(
  {
    available: [3, 3, 2],
    max_need: [
      [7, 5, 3],
      [3, 2, 2],
      [9, 0, 2],
      [2, 2, 2],
      [4, 3, 3],
    ],
    allocation: [
      [0, 1, 0],
      [2, 0, 0],
      [3, 0, 2],
      [2, 1, 1],
      [0, 0, 2],
    ],
    pid: 1,
    request: [1, 0, 2],
  },
  null,
  2
);

const SAMPLE_CMH = JSON.stringify(
  {
    wait_for: { 1: [2], 2: [3], 3: [1] },
    site_of: { 1: 0, 2: 1, 3: 2 },
    initiator: 1,
  },
  null,
  2
);

export default function App() {
  const [tab, setTab] = useState("wfg");
  const [wfg, setWfg] = useState(null);
  const [wsStatus, setWsStatus] = useState("connecting");

  const [code, setCode] = useState(SAMPLE_CODE);
  const [staticRes, setStaticRes] = useState(null);
  const [bankerText, setBankerText] = useState(SAMPLE_BANKER);
  const [bankerRes, setBankerRes] = useState(null);
  const [cmhText, setCmhText] = useState(SAMPLE_CMH);
  const [cmhRes, setCmhRes] = useState(null);
  const [errorMsg, setErrorMsg] = useState("");

  const cyContainerRef = useRef(null);
  const cyRef = useRef(null);
  const lastTopologyRef = useRef("");

  useEffect(() => {
    const ws = new WebSocket(WS_URL);
    ws.onopen = () => setWsStatus("connected");
    ws.onclose = () => setWsStatus("disconnected");
    ws.onmessage = (ev) => setWfg(JSON.parse(ev.data));
    return () => ws.close();
  }, []);

  useEffect(() => {
    if (tab !== "wfg" || !cyContainerRef.current) return;
    const cy = cytoscape({
      container: cyContainerRef.current,
      style: [
        {
          selector: "node",
          style: {
            label: "data(label)",
            "background-color": "#2563eb",
            color: "#fff",
            "text-valign": "center",
            "font-size": 11,
            width: 56,
            height: 56,
          },
        },
        {
          selector: "node.cycle",
          style: { "background-color": "#dc2626" },
        },
        {
          selector: "node.victim",
          style: { "background-color": "#d97706", "border-width": 4, "border-color": "#111827" },
        },
        {
          selector: "edge",
          style: {
            label: "data(lock)",
            width: 2.5,
            "line-color": "#64748b",
            "target-arrow-color": "#64748b",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
            "font-size": 10,
          },
        },
        {
          selector: "edge.cycle",
          style: { "line-color": "#dc2626", "target-arrow-color": "#dc2626", width: 4 },
        },
      ],
    });
    cyRef.current = cy;
    lastTopologyRef.current = "";
    return () => {
      cy.destroy();
      cyRef.current = null;
    };
  }, [tab]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy || !wfg) return;

    const topoKey = JSON.stringify({ n: wfg.nodes, e: wfg.edges, c: wfg.cycle, v: wfg.victim?.victims });
    if (topoKey === lastTopologyRef.current) return;
    lastTopologyRef.current = topoKey;

    const cycleSet = new Set(wfg.cycle || []);
    const victimSet = new Set(wfg.victim?.victims || []);
    const elements = [];

    for (const id of wfg.nodes || []) {
      const classes = [];
      if (cycleSet.has(id)) classes.push("cycle");
      if (victimSet.has(id)) classes.push("victim");
      elements.push({
        data: { id: String(id), label: `T-${String(id).slice(-4)}` },
        classes: classes.join(" "),
      });
    }
    (wfg.edges || []).forEach((e, idx) => {
      const inCycle = cycleSet.has(e.source) && cycleSet.has(e.target);
      elements.push({
        data: { id: `e${idx}`, source: String(e.source), target: String(e.target), lock: e.lock },
        classes: inCycle ? "cycle" : "",
      });
    });

    cy.elements().remove();
    if (elements.length > 0) {
      cy.add(elements);
      cy.layout({ name: "circle", padding: 30 }).run();
    }
  }, [wfg, tab]);

  async function postJson(path, body) {
    setErrorMsg("");
    const res = await fetch(`${API}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Yêu cầu thất bại");
    return data;
  }

  async function triggerDemo(scenario) {
    try {
      await postJson(`/api/demo/start/${scenario}`, {});
    } catch (e) {
      setErrorMsg(e.message);
    }
  }

  return (
    <div style={{ fontFamily: "system-ui, sans-serif", maxWidth: 1120, margin: "0 auto", padding: 20 }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
        <h2 style={{ margin: 0 }}>DeadlockWatch — Giám sát &amp; Phân tích Bế tắc</h2>
        <span style={{ fontSize: 13, color: wsStatus === "connected" ? "#16a34a" : "#dc2626" }}>
          WebSocket: {wsStatus}
        </span>
      </header>

      <nav style={{ display: "flex", gap: 8, marginBottom: 16 }}>
        {[
          ["wfg", "1. Đồ thị chờ (Live)"],
          ["static", "2. Phân tích tĩnh (AST)"],
          ["banker", "3. Thuật toán Banker"],
          ["cmh", "4. Phân tán (CMH)"],
        ].map(([k, label]) => (
          <button
            key={k}
            onClick={() => { setTab(k); setErrorMsg(""); }}
            style={{
              padding: "8px 14px",
              cursor: "pointer",
              border: "1px solid #cbd5e1",
              borderRadius: 6,
              background: tab === k ? "#1e293b" : "#f8fafc",
              color: tab === k ? "#fff" : "#0f172a",
            }}
          >
            {label}
          </button>
        ))}
      </nav>

      {errorMsg && (
        <div style={{ background: "#fee2e2", color: "#991b1b", padding: 10, borderRadius: 6, marginBottom: 12 }}>
          Lỗi: {errorMsg}
        </div>
      )}

      {tab === "wfg" && (
        <div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
            <button onClick={() => triggerDemo("two_way_transfer")}>Chuyển khoản 2 chiều</button>
            <button onClick={() => triggerDemo("three_lock_cycle")}>Chu trình 3 khóa</button>
            <button onClick={() => triggerDemo("dining_philosophers")}>5 triết gia ăn tối</button>
            <button onClick={() => triggerDemo("rwlock_upgrade")}>Khóa chia sẻ (RWLock)</button>
            <button onClick={() => triggerDemo("safe_ordered")}>Chạy an toàn</button>
            <button onClick={() => postJson("/api/demo/reset", {})}>Reset</button>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: 16 }}>
            <div
              ref={cyContainerRef}
              style={{ height: 420, border: "1px solid #cbd5e1", borderRadius: 8, background: "#f8fafc" }}
            />
            <div style={{ border: "1px solid #cbd5e1", borderRadius: 8, padding: 12, fontSize: 13 }}>
              <h4 style={{ marginTop: 0 }}>Báo cáo thời gian thực</h4>
              <p><b>Kịch bản:</b> {wfg?.scenario || "idle"}</p>
              <p>
                <b>Trạng thái:</b>{" "}
                <span style={{ color: wfg?.has_deadlock ? "#dc2626" : "#16a34a", fontWeight: 700 }}>
                  {wfg?.has_deadlock ? "PHÁT HIỆN BẾ TẮC" : "Bình thường"}
                </span>
              </p>
              <p><b>Chu trình:</b> {wfg?.cycle?.length ? wfg.cycle.join(" → ") : "Không có"}</p>
              <p>
                <b>Nạn nhân đề xuất (màu cam):</b>{" "}
                {wfg?.victim?.victims?.length
                  ? `${wfg.victim.victims.join(", ")} (chi phí = ${wfg.victim.total_cost}, ${wfg.victim.mode})`
                  : "Không có"}
              </p>
              <details>
                <summary style={{ cursor: "pointer", fontWeight: 600 }}>Vết ngăn xếp (Stack traces)</summary>
                <pre style={{ maxHeight: 180, overflow: "auto", fontSize: 11, background: "#f1f5f9", padding: 8 }}>
                  {JSON.stringify(wfg?.stack_traces || {}, null, 2)}
                </pre>
              </details>
            </div>
          </div>
        </div>
      )}

      {tab === "static" && (
        <div>
          <textarea
            rows={10}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            style={{ width: "100%", fontFamily: "monospace", padding: 10 }}
          />
          <button
            style={{ marginTop: 8 }}
            onClick={async () => {
              try {
                setStaticRes(await postJson("/api/static-analyze", { source: code }));
              } catch (e) { setErrorMsg(e.message); }
            }}
          >
            Phân tích thứ tự xin khóa
          </button>
          {staticRes && (
            <pre style={{ background: "#f1f5f9", padding: 12, marginTop: 12, borderRadius: 6 }}>
              {JSON.stringify(staticRes, null, 2)}
            </pre>
          )}
        </div>
      )}

      {tab === "banker" && (
        <div>
          <textarea
            rows={14}
            value={bankerText}
            onChange={(e) => setBankerText(e.target.value)}
            style={{ width: "100%", fontFamily: "monospace", padding: 10 }}
          />
          <button
            style={{ marginTop: 8 }}
            onClick={async () => {
              try {
                setBankerRes(await postJson("/api/banker/request", JSON.parse(bankerText)));
              } catch (e) { setErrorMsg(e.message); }
            }}
          >
            Kiểm tra an toàn &amp; Cấp phát
          </button>
          {bankerRes && (
            <pre style={{ background: "#f1f5f9", padding: 12, marginTop: 12, borderRadius: 6 }}>
              {JSON.stringify(bankerRes, null, 2)}
            </pre>
          )}
        </div>
      )}

      {tab === "cmh" && (
        <div>
          <textarea
            rows={8}
            value={cmhText}
            onChange={(e) => setCmhText(e.target.value)}
            style={{ width: "100%", fontFamily: "monospace", padding: 10 }}
          />
          <button
            style={{ marginTop: 8 }}
            onClick={async () => {
              try {
                setCmhRes(await postJson("/api/cmh/simulate", JSON.parse(cmhText)));
              } catch (e) { setErrorMsg(e.message); }
            }}
          >
            Chạy mô phỏng Chandy-Misra-Haas
          </button>
          {cmhRes && (
            <pre style={{ background: "#f1f5f9", padding: 12, marginTop: 12, borderRadius: 6 }}>
              {JSON.stringify(cmhRes, null, 2)}
            </pre>
          )}
        </div>
      )}
    </div>
  );
}