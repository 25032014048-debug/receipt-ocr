import { useEffect, useState } from "react";

const MAX_BYTES = 10 * 1024 * 1024;
const rupiah = (n) => (n === null || n === "" || n === undefined || Number.isNaN(Number(n)) ? "-" : new Intl.NumberFormat("id-ID", { maximumFractionDigits: 2 }).format(Number(n)));

export function toNum(v) {
  if (typeof v === "number") return v;
  let s = String(v ?? "").replace(/[^\d.,]/g, "");
  if (!s) return 0;
  if (/^\d{1,3}([.,]\d{3})+$/.test(s)) return Number(s.replace(/[.,]/g, ""));
  const i = Math.max(s.lastIndexOf("."), s.lastIndexOf(","));
  if (i >= 0) s = s.slice(0, i).replace(/[.,]/g, "") + "." + s.slice(i + 1);
  return Number(s);
}

async function api(path, opts) {
  const r = await fetch(`/api${path}`, opts);
  if (!r.ok) {
    let msg = `Permintaan gagal (HTTP ${r.status}).`;
    try { msg = (await r.json()).detail || msg; } catch { /* body bukan JSON */ }
    throw new Error(msg);
  }
  return r;
}

export default function App() {
  const [tab, setTab] = useState("upload");
  const [toast, setToast] = useState(null);
  const notify = (msg, kind = "ok") => { setToast({ msg, kind }); setTimeout(() => setToast(null), 4000); };
  const tabs = [["upload", "Catat nota"], ["history", "Riwayat"], ["monitor", "Monitoring"]];
  return (
    <div className="shell">
      <header>
        <h1>Catat Nota</h1>
        <nav aria-label="Menu utama">
          {tabs.map(([k, label]) => (
            <button key={k} className={tab === k ? "on" : ""} aria-current={tab === k ? "page" : undefined} onClick={() => setTab(k)}>{label}</button>
          ))}
        </nav>
      </header>
      <main>
        {tab === "upload" && <Upload notify={notify} onSaved={() => setTab("history")} />}
        {tab === "history" && <History notify={notify} />}
        {tab === "monitor" && <Monitor />}
      </main>
      {toast && <div className={`toast ${toast.kind}`} role="status">{toast.msg}</div>}
    </div>
  );
}

function Upload({ notify, onSaved }) {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);
  const [form, setForm] = useState(null);
  const [conf, setConf] = useState({});
  const [saving, setSaving] = useState(false);

  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  const reset = () => { setFile(null); setPreview(null); setRes(null); setForm(null); };

  function pick(f) {
    if (!f) return;
    if (!/^image\/(jpeg|png)$/.test(f.type)) return notify("Format harus JPG atau PNG.", "err");
    if (f.size > MAX_BYTES) return notify("Ukuran foto maksimal 10 MB.", "err");
    setFile(f); setPreview(URL.createObjectURL(f)); setRes(null); setForm(null);
  }

  async function read() {
    setBusy(true);
    try {
      const fd = new FormData(); fd.append("file", file);
      const data = await (await api("/ocr", { method: "POST", body: fd })).json();
      const f = data.fields;
      setRes(data);
      setConf({ store: f.store.confidence, date: f.date.confidence, total: f.total.confidence });
      setForm({ store: f.store.value || "", date: f.date.value || "", total: f.total.value ?? "", items: f.items });
    } catch (e) { notify(e.message, "err"); }
    setBusy(false);
  }

  const edit = (k, v) => { setForm((p) => ({ ...p, [k]: v })); setConf((p) => ({ ...p, [k]: 1 })); };
  const editItem = (i, k, v) => setForm((p) => ({ ...p, items: p.items.map((it, j) => (j === i ? { ...it, [k]: v, confidence: 1 } : it)) }));
  const addItem = () => setForm((p) => ({ ...p, items: [...p.items, { name: "", qty: 1, price: 0, confidence: 1 }] }));
  const delItem = (i) => setForm((p) => ({ ...p, items: p.items.filter((_, j) => j !== i) }));

  async function save() {
    setSaving(true);
    try {
      await api("/receipts", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          store: form.store.trim(), date: form.date || null, total: form.total === "" ? null : toNum(form.total),
          items: form.items.filter((i) => i.name.trim()).map((i) => ({ name: i.name.trim(), qty: toNum(i.qty) || 1, price: toNum(i.price) })),
        }),
      });
      notify("Nota disimpan."); reset(); onSaved();
    } catch (e) { notify(e.message, "err"); }
    setSaving(false);
  }

  if (!file) {
    return (
      <section className="intro">
        <h2>Foto nota, lalu cukup periksa hasilnya.</h2>
        <p>Nama toko, tanggal, daftar item, dan total terbaca otomatis. Anda hanya mengoreksi yang keliru.</p>
        <div className="actions">
          <label className="btn primary">Ambil foto<input type="file" accept="image/jpeg,image/png" capture="environment" hidden onChange={(e) => pick(e.target.files[0])} /></label>
          <label className="btn">Pilih dari galeri<input type="file" accept="image/jpeg,image/png" hidden onChange={(e) => pick(e.target.files[0])} /></label>
        </div>
        <p className="hint">JPG atau PNG, maksimal 10 MB. Foto diproses di server sendiri dan tidak dikirim ke pihak ketiga.</p>
      </section>
    );
  }

  const thr = res?.threshold ?? 0.85;
  const low = (k) => form && (conf[k] < thr || form[k] === "" || form[k] === null);
  const sum = form ? form.items.reduce((a, i) => a + toNum(i.price), 0) : 0;
  const mismatch = form && form.total !== "" && form.items.length > 0 && Math.abs(sum - toNum(form.total)) > 0.5;

  return (
    <section className="review">
      <figure className="paper"><img src={preview} alt="Foto nota yang diunggah" /></figure>
      <div className="panel">
        {!form ? (
          <>
            <h2>Foto siap dibaca</h2>
            <div className="actions">
              <button className="btn primary" disabled={busy} onClick={read}>{busy ? "Membaca nota..." : "Baca nota"}</button>
              <button className="btn" disabled={busy} onClick={reset}>Ganti foto</button>
            </div>
            {busy && <p className="hint">Proses di CPU bisa memakan beberapa detik.</p>}
          </>
        ) : (
          <>
            <h2>Periksa hasil</h2>
            {res.low_confidence.length > 0 || form.items.some((i) => i.confidence < thr)
              ? <p className="hint">Bagian bergaris kuning kurang yakin terbaca. Periksa dengan foto di samping.</p>
              : <p className="hint">Semua bagian terbaca dengan yakin. Tetap cek sekilas sebelum menyimpan.</p>}
            <label className={`field ${low("store") ? "low" : ""}`}>Nama toko
              <input value={form.store} onChange={(e) => edit("store", e.target.value)} /></label>
            <label className={`field ${low("date") ? "low" : ""}`}>Tanggal
              <input type="date" value={form.date} onChange={(e) => edit("date", e.target.value)} /></label>
            <div className="items">
              <div className="items-head"><span>Item</span><span>Jml</span><span>Harga</span><span /></div>
              {form.items.map((it, i) => (
                <div key={i} className={`item ${it.confidence < thr ? "low" : ""}`}>
                  <input aria-label="Nama item" value={it.name} onChange={(e) => editItem(i, "name", e.target.value)} />
                  <input aria-label="Jumlah" className="num" inputMode="decimal" value={it.qty} onChange={(e) => editItem(i, "qty", e.target.value)} />
                  <input aria-label="Harga" className="num" inputMode="decimal" value={it.price} onChange={(e) => editItem(i, "price", e.target.value)} />
                  <button className="x" aria-label={`Hapus ${it.name || "item"}`} onClick={() => delItem(i)}>×</button>
                </div>
              ))}
              {form.items.length === 0 && <p className="hint">Tidak ada item terdeteksi. Tambahkan manual bila perlu.</p>}
              <button className="btn small" onClick={addItem}>Tambah item</button>
            </div>
            <label className={`field ${low("total") ? "low" : ""}`}>Total
              <input className="num" inputMode="decimal" value={form.total} onChange={(e) => edit("total", e.target.value)} /></label>
            {mismatch && <p className="warn">Jumlah harga item ({rupiah(sum)}) berbeda dari total ({rupiah(toNum(form.total))}). Bisa karena pajak atau diskon, atau ada item yang salah baca.</p>}
            <div className="actions">
              <button className="btn primary" disabled={saving} onClick={save}>{saving ? "Menyimpan..." : "Simpan nota"}</button>
              <button className="btn" onClick={reset}>Batal</button>
            </div>
          </>
        )}
      </div>
    </section>
  );
}

function History({ notify }) {
  const [rows, setRows] = useState(null);
  const load = () => api("/receipts").then((r) => r.json()).then(setRows).catch((e) => notify(e.message, "err"));
  useEffect(() => { load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  async function del(id) {
    if (!window.confirm("Hapus nota ini?")) return;
    try { await api(`/receipts/${id}`, { method: "DELETE" }); notify("Nota dihapus."); load(); } catch (e) { notify(e.message, "err"); }
  }
  if (!rows) return <p className="hint">Memuat riwayat...</p>;
  return (
    <section>
      <div className="bar"><h2>Riwayat nota</h2><a className="btn" href="/api/receipts/export.csv" download>Unduh rekap CSV</a></div>
      {rows.length === 0 ? <p className="hint">Belum ada nota tersimpan. Mulai dari menu Catat nota.</p> : (
        <div className="scroll"><table>
          <thead><tr><th>Tanggal</th><th>Toko</th><th>Item</th><th className="r">Total</th><th /></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id}><td>{r.date || "-"}</td><td>{r.store || "-"}</td><td>{r.items.length}</td><td className="r num">{rupiah(r.total)}</td>
              <td><button className="btn small" onClick={() => del(r.id)}>Hapus</button></td></tr>
          ))}</tbody>
        </table></div>
      )}
    </section>
  );
}

function Monitor() {
  const url = "/grafana/d/receipt-ocr/receipt-ocr?orgId=1&refresh=10s&kiosk";
  return (
    <section>
      <div className="bar"><h2>Monitoring layanan</h2><a className="btn" href={url} target="_blank" rel="noreferrer">Buka di tab baru</a></div>
      <p className="hint">Latensi, jumlah request, tingkat error, serta CPU dan memori container. Halaman ini belum memakai login.</p>
      <iframe title="Dashboard Grafana" src={url} className="grafana" />
    </section>
  );
}
