// Stage 1: which design and scan files are stored, and what decoding each one showed.
import { useRef } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, CheckCircle2, CircleAlert, CircleDashed, FileUp } from 'lucide-react'
import SectionLabel from '../components/common/SectionLabel'
import { formatBytes, formatCount, formatExtent, MAX_UPLOAD_BYTES, SUPPORTED_UPLOAD_SUFFIXES, UPLOAD_ACCEPT } from '../features/pointcloud/point-cloud'
import { CLOUD_KINDS, CLOUD_LABELS, CLOUD_SUBTITLES, useWorkspace } from '../features/pointcloud/use-dataset'
import type { CloudInput, CloudKind } from '../types/project'

function InputCard({ kind, input, onFile, busy }: {
  kind: CloudKind
  input: CloudInput | null
  onFile: (kind: CloudKind, file: File) => void
  busy: boolean
}) {
  const inputRef = useRef<HTMLInputElement>(null)
  const status = input === null ? 'missing' : input.valid ? 'loaded' : 'invalid'

  return (
    <article className={`input-card status-${status}`}>
      <header>
        <div>
          <span className="eyebrow">{kind === 'design' ? 'DESIGN MODEL' : 'AS-BUILT LIDAR SCAN'}</span>
          <strong>{CLOUD_LABELS[kind]}</strong>
          <small>{CLOUD_SUBTITLES[kind]}</small>
        </div>
        <span className={`input-status input-status-${status}`}>
          {status === 'loaded' ? <CheckCircle2 size={13} /> : status === 'invalid' ? <CircleAlert size={13} /> : <CircleDashed size={13} />}
          {status === 'loaded' ? 'Loaded' : status === 'invalid' ? 'Unreadable' : 'Not loaded'}
        </span>
      </header>

      {input === null ? (
        <p className="input-empty">No file is stored for this dataset yet. Load the bundled sample pair or upload a {SUPPORTED_UPLOAD_SUFFIXES.join(' or ')} file, up to {MAX_UPLOAD_BYTES / (1024 * 1024)} MiB.</p>
      ) : (
        <>
          <dl className="input-facts">
            <div><dt>File</dt><dd title={input.filename}>{input.filename}</dd></div>
            <div><dt>Source</dt><dd>{input.source === 'sample' ? 'Bundled sample' : 'Uploaded'}</dd></div>
            <div><dt>Size</dt><dd>{formatBytes(input.sizeBytes)}</dd></div>
            <div><dt>Points</dt><dd>{input.pointCount === null ? '—' : formatCount(input.pointCount)}</dd></div>
            <div><dt>Extent</dt><dd>{input.bounds ? formatExtent(input.bounds, 'units') : '—'}</dd></div>
            <div><dt>Attributes</dt><dd>{input.valid ? [input.hasColors ? 'colour' : null, input.hasNormals ? 'normals' : null].filter(Boolean).join(', ') || 'xyz only' : '—'}</dd></div>
          </dl>
          {input.error && <p className="input-error"><CircleAlert size={13} /> {input.error}</p>}
        </>
      )}

      <div className="input-card-actions">
        <input
          ref={inputRef} type="file" accept={UPLOAD_ACCEPT} hidden
          aria-label={`Upload ${CLOUD_LABELS[kind]}`}
          onChange={(event) => {
            const file = event.target.files?.[0]
            if (file) onFile(kind, file)
            event.target.value = ''
          }}
        />
        <button className="button button-outline" disabled={busy} onClick={() => inputRef.current?.click()}>
          <FileUp size={14} /> {input ? 'Replace file' : 'Upload file'}
        </button>
      </div>
    </article>
  )
}

export default function PointCloudInputRoute() {
  const { state, ready, busy, uploadFile } = useWorkspace()

  return (
    <section className="pipeline-section">
      <div className="panel-heading">
        <div>
          <SectionLabel number="02">STAGE 1 · DATA INPUT</SectionLabel>
          <h3>Design model and LiDAR scan</h3>
        </div>
        <span className={`stage-badge ${ready ? 'stage-done' : 'stage-waiting'}`}>
          {ready ? <CheckCircle2 size={13} /> : <CircleDashed size={13} />}
          {ready ? 'Both inputs stored and readable' : 'Waiting for a readable pair'}
        </span>
      </div>

      <p className="stage-intro">
        Each file is stored on the server and then decoded by the preprocessing module. The point count, extent
        and attributes below are what that decode actually found — a file that cannot be read is reported as
        unreadable rather than skipped silently.
      </p>

      <div className="input-grid">
        {CLOUD_KINDS.map((kind) => (
          <InputCard
            key={kind} kind={kind}
            input={kind === 'design' ? state?.inputs.design ?? null : state?.inputs.asBuilt ?? null}
            onFile={(cloudKind, file) => void uploadFile(cloudKind, file)}
            busy={busy !== null}
          />
        ))}
      </div>

      <div className="stage-advance">
        {ready ? (
          <Link className="button button-dark" to="../preprocessing">
            Continue to preprocessing <ArrowRight size={14} />
          </Link>
        ) : (
          <p className="pipeline-empty">
            Load the bundled synthetic pair with the button above, or upload your own .ply / .pcd files. Both a
            design and an as-built cloud must decode before preprocessing can run.
          </p>
        )}
      </div>
    </section>
  )
}
