import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../features/auth/auth'
import { saveFirebaseProject } from '../features/projects/firebase-projects'
import { ArrowLeft, ArrowRight, Building2, Check, FileUp, Image, MapPin } from 'lucide-react'
import SectionLabel from '../components/common/SectionLabel'
import { createProject } from '../features/projects/projects-store'
import type { ProjectFile } from '../features/projects/projects'

export default function NewProjectRoute() {
  const navigate = useNavigate()
  const { session } = useAuth()
  const [name, setName] = useState('')
  const [client, setClient] = useState('')
  const [location, setLocation] = useState('')
  const [level, setLevel] = useState('')
  const [designFile, setDesignFile] = useState<File | null>(null)
  const [scanFile, setScanFile] = useState<File | null>(null)
  const [imageFiles, setImageFiles] = useState<File[]>([])
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    if (!designFile || !scanFile) {
      setError('Select both the design model and the as-built scan to continue.')
      return
    }
    try {
      const files: ProjectFile[] = [
        { kind: 'Design model', name: designFile.name, size: `${(designFile.size / 1024 / 1024).toFixed(1)} MB` },
        { kind: 'As-built scan', name: scanFile.name, size: `${(scanFile.size / 1024 / 1024).toFixed(1)} MB` },
        ...imageFiles.map((file) => ({ kind: 'Building image' as const, name: file.name, size: `${(file.size / 1024 / 1024).toFixed(1)} MB` })),
      ]
      const project = createProject({ name, client, location, level, files })
      if (session?.user.id.startsWith('firebase:')) {
        await saveFirebaseProject(session.user.id, project)
      }
      navigate(`/projects/${project.id}`)
    } catch (cause: unknown) {
      setError(cause instanceof Error ? `Project was saved locally, but Firebase sync failed: ${cause.message}` : 'Project was saved locally, but Firebase sync failed.')
    }
  }

  return (
    <div className="form-page">
      <LinkToDashboard onClick={() => navigate('/')} />
      <div className="form-intro"><SectionLabel number="01">PROJECT SETUP</SectionLabel><h2>Start with the plan.<br /><em>Verify what got built.</em></h2><p>Add the BIM design, the as-built point cloud, and optional site photos.</p></div>
      <div className="demo-notice"><span>LOCAL DEMO</span> Files are selected in the browser only; they are not uploaded or analyzed.</div>
      <form className="project-form" onSubmit={submit}>
        <div className="form-section-heading"><span>01</span><div><strong>Project details</strong><small>Tell us where this work is happening.</small></div></div>
        <div className="form-grid">
          <label>Project name<input required value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. North Tower Expansion" /></label>
          <label>Client / organization<input required value={client} onChange={(event) => setClient(event.target.value)} placeholder="e.g. Meridian Construction" /></label>
          <label><span>Location <MapPin size={13} /></span><input required value={location} onChange={(event) => setLocation(event.target.value)} placeholder="City, State" /></label>
          <label><span>Level / area <Building2 size={13} /></span><input required value={level} onChange={(event) => setLevel(event.target.value)} placeholder="e.g. Level 07" /></label>
        </div>

        <div className="form-section-heading upload-section-heading"><span>02</span><div><strong>Upload files</strong><small>Design model and as-built point cloud are required. Building images are optional.</small></div></div>
        <div className="upload-grid">
          <UploadCard title="Design Model (Required)" detail="Upload BIM Model · .ifc" accept=".ifc" file={designFile} onFile={setDesignFile} />
          <UploadCard title="As-Built Point Cloud (Required)" detail="Upload Point Cloud · .ply, .pcd, .las, .laz, .xyz" accept=".ply,.pcd,.las,.laz,.xyz" file={scanFile} onFile={setScanFile} />
          <label className={`upload-card ${imageFiles.length ? 'has-file' : ''}`}>
            <input type="file" accept=".jpg,.jpeg,.png" multiple onChange={(event) => setImageFiles(Array.from(event.target.files ?? []))} />
            <span className="upload-symbol">{imageFiles.length ? <Check size={19} /> : <Image size={19} />}</span>
            <strong>Building Images (Optional)</strong>
            <small>{imageFiles.length ? imageFiles.map((file) => file.name).join(', ') : 'Upload photos or panoramic images for visual documentation'}</small>
            <span className="upload-prompt">{imageFiles.length ? `${imageFiles.length} image${imageFiles.length === 1 ? '' : 's'} selected · change files` : 'Upload Building Images · .jpg, .jpeg, .png'}</span>
          </label>
        </div>
        {error && <p className="form-error" role="alert">{error}</p>}
        <div className="form-actions"><span><Check size={14} /> You can add project details now; processing is not connected yet.</span><button className="button button-dark" type="submit">Create project <ArrowRight size={15} /></button></div>
      </form>
    </div>
  )
}

function LinkToDashboard({ onClick }: { onClick: () => void }) {
  return <button className="back-link" type="button" onClick={onClick}><ArrowLeft size={14} />Back to dashboard</button>
}

function UploadCard({ title, detail, accept, file, onFile }: { title: string; detail: string; accept: string; file: File | null; onFile: (file: File | null) => void }) {
  return (
    <label className={`upload-card ${file ? 'has-file' : ''}`}>
      <input type="file" accept={accept} onChange={(event) => onFile(event.target.files?.[0] ?? null)} />
      <span className="upload-symbol">{file ? <Check size={19} /> : <FileUp size={19} />}</span>
      <strong>{title}</strong>
      <small>{file ? file.name : detail}</small>
      <span className="upload-prompt">{file ? `${(file.size / 1024 / 1024).toFixed(1)} MB · change file` : 'Browse files or drop here'}</span>
    </label>
  )
}
