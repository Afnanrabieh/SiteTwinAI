import { useState, type DragEvent, type FormEvent, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../features/auth/auth'
import { saveFirebaseProject } from '../features/projects/firebase-projects'
import { ArrowLeft, ArrowRight, Boxes, Building2, Check, CircleCheck, FileText, Image, Loader2, MapPin, Play, UploadCloud } from 'lucide-react'
import constructionSketch from '../assets/images/construction-sketch-wide.webp'
import pointCloudForest from '../assets/images/point-cloud-forest.jpg'
import SectionLabel from '../components/common/SectionLabel'
import useShell from '../components/layout/use-shell'
import { createProject } from '../features/projects/projects-store'
import { api } from '../services/api'
import {
  describeUploadProblem, formatBytes, MAX_UPLOAD_BYTES, SUPPORTED_UPLOAD_SUFFIXES,
  toDatasetId, UPLOAD_ACCEPT,
} from '../features/pointcloud/point-cloud'
import type { CloudInput, CloudKind, DatasetState } from '../types/project'
import type { ProjectFile } from '../features/projects/projects'

/**
 * A project id is needed before the record exists, because the dataset the files are
 * uploaded into is derived from it. It must satisfy the API's dataset-id pattern.
 */
function newProjectId(): string {
  return `st-${Date.now().toString(36)}-${Math.floor(Math.random() * 1296).toString(36).padStart(2, '0')}`
}

/** The file record for a cloud the backend has confirmed it stored. */
function storedFile(kind: 'Design model' | 'As-built scan', file: File, input: CloudInput | null): ProjectFile {
  return {
    kind,
    name: file.name,
    size: formatBytes(input?.sizeBytes ?? file.size),
    sizeBytes: input?.sizeBytes ?? file.size,
    ...(input?.storedName ? { storedName: input.storedName } : {}),
  }
}

export default function NewProjectRoute() {
  const navigate = useNavigate()
  const { session } = useAuth()
  const { notify } = useShell()
  const [name, setName] = useState('')
  const [client, setClient] = useState('')
  const [location, setLocation] = useState('')
  const [level, setLevel] = useState('')
  const [designFile, setDesignFile] = useState<File | null>(null)
  const [scanFile, setScanFile] = useState<File | null>(null)
  const [imageFiles, setImageFiles] = useState<File[]>([])
  const [error, setError] = useState('')
  /** Non-null while files are being uploaded; also what blocks a second submit. */
  const [progress, setProgress] = useState<string | null>(null)

  /**
   * Upload both clouds, then record the project.
   *
   * The order matters. The files go to the backend first and the project record is
   * written only once the backend has confirmed both, so a failed upload cannot leave
   * a project that claims to have data behind it. If the second upload fails after the
   * first succeeded, the half-filled dataset is cleared through the endpoint that
   * already exists for it, and nothing is saved.
   */
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (progress) return
    setError('')

    if (!designFile || !scanFile) {
      setError('Select both the design model and the as-built scan to continue.')
      return
    }
    const rejected = [designFile, scanFile].map(describeUploadProblem).find(Boolean)
    if (rejected) {
      setError(rejected)
      return
    }

    const projectId = newProjectId()
    const datasetId = toDatasetId(projectId)
    let uploadedAny = false

    try {
      const uploads: { kind: CloudKind; file: File; label: string }[] = [
        { kind: 'design', file: designFile, label: 'design model' },
        { kind: 'as-built', file: scanFile, label: 'as-built point cloud' },
      ]
      let state: DatasetState | null = null
      for (const upload of uploads) {
        setProgress(`Uploading the ${upload.label} (${formatBytes(upload.file.size)})…`)
        state = await api.pointCloud.uploadInput(datasetId, upload.kind, upload.file)
        uploadedAny = true
        // The backend decodes each stored file and reports what it found. A file it
        // cannot read is stored but useless, so it is not reported as a success.
        const entry = upload.kind === 'design' ? state.inputs.design : state.inputs.asBuilt
        if (!entry?.valid) {
          throw new Error(
            entry?.error
              ?? `The ${upload.label} was stored but could not be decoded as a point cloud.`,
          )
        }
      }

      setProgress('Saving the project…')
      const files: ProjectFile[] = [
        storedFile('Design model', designFile, state?.inputs.design ?? null),
        storedFile('As-built scan', scanFile, state?.inputs.asBuilt ?? null),
        // Images are not sent: the pipeline has no reader for them, so they are
        // recorded as selected rather than described as uploaded.
        ...imageFiles.map((file) => ({ kind: 'Building image' as const, name: file.name, size: formatBytes(file.size), sizeBytes: file.size })),
      ]
      const project = createProject({
        id: projectId, name, client, location, level, files,
        datasetId, uploadStatus: 'uploaded',
      })

      // Firestore holds the metadata and the stored file names, never the point-cloud
      // bytes. Its failure does not undo an upload that has already succeeded, so the
      // project stands and the reason is reported instead of being swallowed.
      if (session?.user.id.startsWith('firebase:')) {
        try {
          await saveFirebaseProject(session.user.id, project)
        } catch (cause: unknown) {
          notify(`Files uploaded and the project saved in this browser, but Firebase sync failed: ${cause instanceof Error ? cause.message : 'unknown error'}`)
        }
      }
      navigate(`/projects/${project.id}/point-cloud`)
    } catch (cause: unknown) {
      if (uploadedAny) {
        // Leave no half-filled workspace behind; this is the endpoint the workspace's
        // own "Clear dataset" button uses.
        await api.pointCloud.clear(datasetId).catch(() => undefined)
      }
      setError(cause instanceof Error ? cause.message : 'The upload failed and the project was not created.')
    } finally {
      setProgress(null)
    }
  }

  return (
    <div className="form-page input-page">
      <LinkToDashboard onClick={() => navigate('/')} />
      <div className="form-intro"><SectionLabel number="01">DATA INPUT</SectionLabel><h2>Upload Your Data</h2><p>Add the Design Model and the As-Built Point Cloud to start the analysis process.</p></div>
      <div className="input-columns">
      <div className="input-main">
      <div className="measured-notice">
        <span>STORED ON THE SERVER</span>
        The design model and the as-built scan are uploaded to the SiteTwin API and written to the dataset
        workspace this project owns, then decoded to confirm they are readable point clouds. The project is
        recorded only after both files are stored. Building images are kept with the project record only; the
        processing pipeline has no reader for them.
      </div>
      <form className="project-form" onSubmit={submit}>
        <div className="form-section-heading"><span>01</span><div><strong>Project details</strong><small>Tell us where this work is happening.</small></div></div>
        <div className="form-grid">
          <label>Project name<input required value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. North Tower Expansion" /></label>
          <label>Client / organization<input required value={client} onChange={(event) => setClient(event.target.value)} placeholder="e.g. Meridian Construction" /></label>
          <label><span>Location <MapPin size={13} /></span><input required value={location} onChange={(event) => setLocation(event.target.value)} placeholder="City, State" /></label>
          <label><span>Level / area <Building2 size={13} /></span><input required value={level} onChange={(event) => setLevel(event.target.value)} placeholder="e.g. Level 07" /></label>
        </div>

        <div className="form-section-heading upload-section-heading"><span>02</span><div><strong>Upload files</strong><small>Design model and as-built point cloud are required, as {SUPPORTED_UPLOAD_SUFFIXES.join(' or ')} up to {MAX_UPLOAD_BYTES / (1024 * 1024)} MiB each. Building images are optional.</small></div></div>
        <div className="upload-grid">
          <UploadCard title="Design Model" detail={`(${SUPPORTED_UPLOAD_SUFFIXES.join(' / ').toUpperCase().replaceAll('.', '')} point cloud)`} accept={UPLOAD_ACCEPT} icon={Boxes} file={designFile} onFile={setDesignFile} onReject={setError} disabled={progress !== null} />
          <UploadCard title="As-Built Point Cloud" detail={`(${SUPPORTED_UPLOAD_SUFFIXES.join(' / ').toUpperCase().replaceAll('.', '')} point cloud)`} accept={UPLOAD_ACCEPT} icon={ScatterIcon} file={scanFile} onFile={setScanFile} onReject={setError} disabled={progress !== null} />
        </div>
        <label className={`upload-card upload-card-wide ${imageFiles.length ? 'has-file' : ''}`}>
          <input type="file" accept=".jpg,.jpeg,.png" multiple onChange={(event) => setImageFiles(Array.from(event.target.files ?? []))} />
          <span className="upload-symbol">{imageFiles.length ? <Check size={20} /> : <Image size={20} />}</span>
          <strong>Building Images (Optional)</strong>
          <small>{imageFiles.length ? imageFiles.map((file) => file.name).join(', ') : 'Photos or panoramic images for visual documentation · .jpg, .png'}</small>
          <span className="upload-prompt">{imageFiles.length ? `${imageFiles.length} image${imageFiles.length === 1 ? '' : 's'} selected · change files` : 'Click to browse your images'}</span>
        </label>

        {(designFile || scanFile) && (
          <div className="uploaded-files">
            <h3><CircleCheck size={18} /> Selected files</h3>
            <div className="uploaded-grid">
              {designFile && <UploadedCard icon={Boxes} kind="Design Model" file={designFile} />}
              {scanFile && <UploadedCard icon={ScatterIcon} kind="Point Cloud" file={scanFile} />}
            </div>
          </div>
        )}
        {error && <p className="form-error" role="alert">{error}</p>}
        {progress && <p className="form-progress" role="status"><Loader2 size={14} className="spin" /> {progress}</p>}
        <div className="form-actions">
          <button className="button button-dark button-hero" type="submit" disabled={progress !== null}>
            {progress
              ? <><i><Loader2 size={14} className="spin" /></i> Uploading…</>
              : <><i><Play size={14} fill="currentColor" /></i> Upload &amp; start analysis <ArrowRight size={15} /></>}
          </button>
          <span><Check size={14} /> Both clouds are stored on the server, then opened in the point-cloud pipeline where preprocessing, registration and deviation detection run on them.</span>
        </div>
      </form>
      </div>

      <aside className="input-rail">
        <figure className="rail-figure">
          <img src={pointCloudForest} alt="A forest canopy captured as a point cloud, every leaf and trunk drawn as measured points" loading="lazy" decoding="async" />
          <figcaption>A point cloud is nothing but measured points — millions of them, each one a place the scanner actually reached.</figcaption>
        </figure>
        <div className="rail-card">
          <h3>What happens after you upload</h3>
          <ol>
            <li><strong>Stored</strong>Both clouds are written to this project's dataset workspace and decoded to confirm they are readable.</li>
            <li><strong>Preprocessed</strong>Downsampling, outlier removal and normals run on the server, and report the counts they measured.</li>
            <li><strong>Compared</strong>Registration aligns the scan to the design, then deviation detection measures where the two differ.</li>
          </ol>
        </div>
        <p className="rail-note">
          Accepted formats: {SUPPORTED_UPLOAD_SUFFIXES.join(', ')} up to {MAX_UPLOAD_BYTES / (1024 * 1024)} MiB per file.
          Nothing is analysed until both files are stored.
        </p>
      </aside>
      </div>

      <figure className="page-sketch">
        <img src={constructionSketch} alt="Architectural sketch of a modern multi-building development under construction, with tower cranes" loading="lazy" decoding="async" />
      </figure>
    </div>
  )
}

function LinkToDashboard({ onClick }: { onClick: () => void }) {
  return <button className="back-link" type="button" onClick={onClick}><ArrowLeft size={14} />Back to dashboard</button>
}

function megabytes(file: File) {
  return `${(file.size / 1024 / 1024).toFixed(1)} MB`
}

function extension(file: File) {
  return file.name.split('.').pop()?.toUpperCase() ?? 'FILE'
}

function ScatterIcon({ size = 20 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      {[[12, 4], [7, 7], [17, 7], [4, 12], [12, 11], [20, 12], [7, 16], [17, 16], [12, 19]].map(([cx, cy]) => (
        <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r="1.5" />
      ))}
    </svg>
  )
}

function UploadCard({ title, detail, accept, icon: Icon, file, onFile, onReject, disabled }: {
  title: string
  detail: string
  accept: string
  icon: (props: { size?: number }) => ReactNode
  file: File | null
  onFile: (file: File | null) => void
  /** Why a chosen file was not accepted, so the reason is shown instead of ignored. */
  onReject: (reason: string) => void
  disabled: boolean
}) {
  const [dragging, setDragging] = useState(false)

  /** Keep a file only when it would survive the upload; say why when it would not. */
  function choose(candidate: File | null) {
    if (!candidate) {
      onFile(null)
      return
    }
    const problem = describeUploadProblem(candidate)
    if (problem) {
      onReject(problem)
      return
    }
    onReject('')
    onFile(candidate)
  }

  function drop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault()
    setDragging(false)
    if (disabled) return
    choose(event.dataTransfer.files?.[0] ?? null)
  }

  return (
    <label
      className={`upload-card ${file ? 'has-file' : ''} ${dragging ? 'is-dragging' : ''}`}
      onDragOver={(event) => { event.preventDefault(); if (!disabled) setDragging(true) }}
      onDragLeave={() => setDragging(false)}
      onDrop={drop}
    >
      <input type="file" accept={accept} disabled={disabled} onChange={(event) => choose(event.target.files?.[0] ?? null)} />
      <span className="upload-symbol"><Icon size={22} /></span>
      <strong>{title}</strong>
      <small>{detail}</small>
      <span className="upload-dropzone">
        <UploadCloud size={26} strokeWidth={1.5} />
        <b>Drag &amp; drop your file here</b>
        <i>or click to browse</i>
      </span>
      {file && (
        <span className="upload-file">
          <FileText size={17} />
          <span><b>{file.name}</b><i>{megabytes(file)} · {extension(file)}</i></span>
          <Check size={16} />
        </span>
      )}
    </label>
  )
}

function UploadedCard({ icon: Icon, kind, file }: { icon: (props: { size?: number }) => ReactNode; kind: string; file: File }) {
  return (
    <div className="uploaded-card">
      <span><Icon size={20} /></span>
      <div><strong>{kind}</strong><small>{megabytes(file)} · {file.name}</small></div>
      <Check size={17} />
    </div>
  )
}
