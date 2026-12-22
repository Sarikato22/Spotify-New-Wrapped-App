import { useState, type FormEvent } from 'react';
import type { Analysis, CategoryComparison, RankedItem } from './types';

const API_URL = import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000';

function RankColumn({ title, items }: { title: string; items: RankedItem[] }) {
  return <div className="rank-column"><h3>{title}</h3>{items.length ? items.map((item) => (
    <div className="rank-row" key={`${title}-${item.rank}-${item.label}`}>
      <span className="rank-pill">{item.rank}</span>
      <span className="rank-label">{item.label}</span>
      {item.score != null && <span className="score">score {item.score.toFixed(3)}</span>}
      {item.streams != null && <span className="score">{item.streams} streams</span>}
      {item.tracks_used != null && <span className="score">{item.tracks_used}/5 songs</span>}
    </div>
  )) : <p className="muted">No list supplied</p>}</div>;
}

function CompareSection({ title, explanation, data }: {
  title: string;
  explanation: string;
  data: CategoryComparison;
}) {
  return <section className="result-section">
    <div className="section-title"><span className="eyebrow">COMPARISON</span><h2>{title}</h2></div>
    <p className="comparison-explanation">{explanation}</p>
    <div className="rank-board"><RankColumn title="Spotify Wrapped" items={data.wrapped}/><RankColumn title="Balanced-Wrapped" items={data.proposed}/></div>
  </section>;
}

export default function App() {
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [uploadMode, setUploadMode] = useState<'zip' | 'folder'>('zip');
  const [year, setYear] = useState('2025');
  const [result, setResult] = useState<Analysis | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (selectedFiles.length === 0) { setError('Choose your Account Data ZIP or the extracted my-account-data folder.'); return; }
    setBusy(true); setError(''); setResult(null);
    const body = new FormData();
    body.append('year', year);
    selectedFiles.forEach((item) => body.append('uploads', item, item.webkitRelativePath || item.name));
    try {
      const response = await fetch(`${API_URL}/api/analyze`, { method: 'POST', body });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? 'Analysis failed.');
      setResult(payload as Analysis);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not reach the analysis API.');
    } finally { setBusy(false); }
  }

  return <main>
    <header className="hero">
      <p className="eyebrow">A LISTENING RECAP, YOUR WAY</p>
      <h1>What did Wrapped see?<br/><em>What else could it say?</em></h1>
      <p className="lede">Compare Spotify’s rankings with Balanced-Wrapped, a transparent formula that balances qualifying plays with listening time.</p>
    </header>

    <section className="steps">
      <div><span>01</span><h2>Request Account Data</h2><p>In <a href="https://www.spotify.com/account/privacy/" target="_blank" rel="noreferrer">Spotify Privacy settings</a>, request <b>Account Data</b>. This export should include a <code>WrappedYYYY.json</code> summary and recent music history.</p></div>
      <div><span>02</span><h2>Download the ZIP</h2><p>Download the Account Data ZIP when Spotify sends it. You can upload it as-is or extract it first.</p></div>
      <div><span>03</span><h2>Upload your account data</h2><p>Choose the ZIP file, or select the extracted <code>my-account-data</code> folder.</p></div>
    </section>

    <section className="upload-panel">
      <div className="panel-heading"><div><p className="eyebrow">YOUR DATA</p><h2>Build your comparison</h2></div><span className="privacy-tag">Processed in memory</span></div>
      <form onSubmit={submit}>
        <div className="form-top">
          <label className="field">Wrapped year<input type="number" min="2015" max={new Date().getFullYear()} step="1" value={year} onChange={(e) => setYear(e.target.value)} /><small>Must match WrappedYYYY.json in the export.</small></label>
          <div className="field upload-field"><span>Spotify Account Data</span>
            <div className="mode-switch"><button type="button" className={uploadMode === 'zip' ? 'selected' : ''} onClick={() => setUploadMode('zip')}>ZIP archive</button><button type="button" className={uploadMode === 'folder' ? 'selected' : ''} onClick={() => setUploadMode('folder')}>Extracted folder</button></div>
            {uploadMode === 'zip' ? <label className="file-picker"><input type="file" accept=".zip,application/zip" onChange={(e) => setSelectedFiles(Array.from(e.target.files ?? []))}/><small>{selectedFiles.length ? selectedFiles[0].name : 'Choose your Account Data ZIP'}</small></label> : <label className="file-picker"><input type="file" multiple {...({ webkitdirectory: '' } as any)} onChange={(e) => setSelectedFiles(Array.from(e.target.files ?? []))}/><small>{selectedFiles.length ? `${selectedFiles.length} files selected` : 'Choose the extracted my-account-data folder'}</small></label>}
          </div>
        </div>
        <div className="auto-wrap-note"><strong>Wrapped summary is automatic.</strong> The matching <code>WrappedYYYY.json</code> and recent music history are read from your Account Data export.</div>
        <div className="form-footer"><p>Upload one Account Data export. Only the selected year is analyzed; uploads are processed in memory and not saved.</p><button disabled={busy}>{busy ? 'Analyzing…' : 'Run comparison'} <span aria-hidden="true">↗</span></button></div>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
    </section>

    {result && <section className="results">
      <div className="results-heading"><p className="eyebrow">YOUR RESULTS · {result.window}</p><h2>Wrapped beside Balanced-Wrapped</h2></div>
      <CompareSection title="Minutes listened" data={result.minutes}
        explanation="Our version adds up listening time from plays that last at least 3 seconds. This leaves out very brief taps when you are skipping through songs. Spotify’s Wrapped total is shown as reported."/>
      <CompareSection title="Top artists" data={result.artists}
        explanation="First, we score each song half by streams and half by listening time. Then we add each artist’s five strongest song scores and divide by five; if they have fewer than five scored songs, the empty spots count as zero. Songs beyond the top five do not add to the score, so a huge catalog has less advantage and one endlessly replayed song cannot carry an artist by itself. Plays of at least 15 seconds add listening time; a play must last longer than 30 seconds to count as a stream."/>
      <CompareSection title="Top songs" data={result.songs}
        explanation="The same 50/50 balance applies as for artists: plays lasting at least 15 seconds add listening time, while a stream must last longer than 30 seconds. That way, replaying your favorite part can add time without counting as another stream."/>
      <CompareSection title="Top albums" data={result.albums}
        explanation="Our version counts album listening time from plays lasting at least 15 seconds. To qualify, an album needs at least 7 different tracks in your history and at least 5 different tracks with a play longer than 30 seconds. We chose five because we assume a typical album has about seven tracks, which gives musicals with longer tracklists a fair chance. Qualifying albums are ranked using an even mix of listening time and the number of tracks heard. We match played songs to albums in your library, so some tracks may be missing."/>
      <ul className="notes">{result.notes.map((note) => <li key={note}>{note}</li>)}</ul>
    </section>}
    <footer><span>Balanced-Wrapped · Spotify Wrapped Compare</span><span>Your export stays in this request and is not saved by the API.</span></footer>
  </main>;
}
