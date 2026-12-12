import './styles.css'

const DEFAULT_CAPTIONS = {
  1: 'Absolute peak',
  2: 'Almost #1',
  3: 'Wild turn',
  4: 'Getting good',
  5: 'Warm-up moment',
}

const state = {
  prefix: 'Top',
  topic: 'animal rescue',
  ratio: 'shorts_9x16',
  overlay: 'title_and_rank',
  selected: 0,
  slots: [],
  urls: [],
  notice: 'Ready. Add local videos to begin.',
}

const SERVER_DOWNLOAD_HOSTS = ['youtube.com', 'youtu.be', 'twitter.com', 'x.com', 'tiktok.com', 'vimeo.com', 'dailymotion.com', 'dai.ly', 'reddit.com', 'redd.it', 'instagram.com', 'facebook.com', 'fb.watch', 'streamable.com', 'twitch.tv']

const $ = (selector) => document.querySelector(selector)
const esc = (value = '') => String(value).replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;' })[char])
const formatTime = (seconds) => `${Math.floor(seconds / 60).toString().padStart(2, '0')}:${(seconds % 60).toFixed(2).padStart(5, '0')}`
const parseTime = (value) => {
  const raw = String(value).trim()
  if (!raw) throw new Error('Empty time')
  if (!raw.includes(':')) return Number(raw)
  const parts = raw.split(':').map(Number)
  if (parts.some(Number.isNaN)) throw new Error('Invalid time')
  if (parts.length === 2) return parts[0] * 60 + parts[1]
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2]
  throw new Error('Invalid time')
}

function newSlot(rank) {
  return { rank, path: '', file: null, start: 0, end: rank === 1 ? 8 : rank === 2 ? 7 : 6, caption: DEFAULT_CAPTIONS[rank] || `Highlight #${rank}` }
}

function title() {
  return `${state.prefix.trim() || 'Top'} ${state.slots.length} ${state.topic.trim() || 'highlights'} moment`
}

function initSlots(count = 5) {
  state.slots = Array.from({ length: count }, (_, index) => newSlot(count - index))
}

function render() {
  const slot = state.slots[state.selected] || state.slots[0]
  state.selected = Math.min(state.selected, Math.max(state.slots.length - 1, 0))
  $('#app').innerHTML = `
    <div class="app-shell">
      <header class="topbar">
        <div>
          <div class="eyebrow">VIDEO TOOLKIT / LOCAL-FIRST</div>
          <h1>VideoCombiner <span>Studio</span></h1>
        </div>
        <div class="status-pills"><span class="pill ready"><i></i> Browser ready</span><span class="pill">Client-side preview</span></div>
      </header>

      <section class="hero-panel">
        <div class="hero-copy">
          <div class="section-kicker">COUNTDOWN SHORTS BUILDER</div>
          <h2>Make every moment<br /><em>count.</em></h2>
          <p>Arrange local clips into a polished countdown storyboard. Your files stay in this browser.</p>
        </div>
        <div class="hero-preview">
          <div class="preview-label">LIVE TITLE PREVIEW</div>
          <div class="preview-title">${esc(title())}</div>
          <div class="preview-meta"><span>${state.slots.length} clips</span><span>${state.ratio === 'shorts_9x16' ? '9:16 Shorts' : '16:9 Landscape'}</span><span>${formatTime(state.slots.reduce((sum, item) => sum + Math.max(0.2, item.end - item.start), 0))} total</span></div>
        </div>
      </section>

      <section class="template-bar card">
        <div class="field compact"><label>CLIPS</label><input id="count" type="number" min="1" max="20" value="${state.slots.length}" /></div>
        <div class="field compact"><label>PREFIX</label><input id="prefix" value="${esc(state.prefix)}" /></div>
        <div class="title-builder"><span class="muted">Your title</span><strong>${esc(title())}</strong></div>
        <div class="field topic-field"><label>TOPIC</label><input id="topic" value="${esc(state.topic)}" /></div>
        <button class="button ghost" id="save-template">Save JSON</button>
        <label class="button ghost file-button">Load JSON<input id="load-template" type="file" accept="application/json" hidden /></label>
      </section>

      <main class="workspace">
        <section class="card storyboard-card">
          <div class="card-heading"><div><div class="section-kicker">01 / STORYBOARD</div><h3>Clip order <span>(${state.slots.length} clips, default #${state.slots.length} → #1)</span></h3></div><div class="heading-actions"><button class="button small" id="move-up">↑ Move up</button><button class="button small" id="move-down">↓ Move down</button><button class="button small" id="reset-order">Reset</button></div></div>
          <div class="table-head"><span>RANK</span><span>SOURCE VIDEO</span><span>START</span><span>END</span><span>DURATION</span><span>CAPTION</span></div>
          <div class="slot-list">${state.slots.map((item, index) => `<button class="slot-row ${index === state.selected ? 'active' : ''}" data-select="${index}"><strong>#${item.rank}</strong><span class="file-name">${item.file ? esc(item.file.name) : '<span class="empty">Drop a video or select below</span>'}</span><span>${item.start.toFixed(2)}s</span><span>${item.end.toFixed(2)}s</span><span>${Math.max(0.2, item.end - item.start).toFixed(2)}s</span><span class="caption">${esc(item.caption || '—')}</span></button>`).join('')}</div>
          <div class="drop-zone" id="drop-zone"><div class="drop-icon">＋</div><div><strong>Drop videos here</strong><span>MP4, MOV, WebM · files remain local</span></div><label class="button accent">Choose files<input id="batch-files" type="file" accept="video/*" multiple hidden /></label></div>
        </section>

        <aside class="side-column">
          <section class="card editor-card"><div class="section-kicker">02 / SELECTED CLIP</div><h3>Editing slot <span>#${slot?.rank ?? '—'}</span></h3><div class="selected-file">${slot?.file ? `<span class="file-dot"></span><span>${esc(slot.file.name)}</span>` : '<span class="empty">No video selected</span>'}</div><div class="editor-actions"><label class="button ghost">Select video<input id="slot-file" type="file" accept="video/*" hidden /></label><button class="button ghost" id="clear-file">Clear</button></div><div class="form-grid"><label>START <input id="start" value="${slot?.start.toFixed(2) ?? '0.00'}" /></label><label>END <input id="end" value="${slot?.end.toFixed(2) ?? '6.00'}" /></label><label class="full">CAPTION <input id="caption" value="${esc(slot?.caption ?? '')}" /></label></div><button class="button accent wide" id="apply-slot">Apply slot changes</button></section>

          <section class="card url-card"><div class="card-heading"><div><div class="section-kicker">03 / BATCH SOURCES</div><h3>URL intake</h3></div><span class="beta">BROWSER MODE</span></div><p class="helper">Paste direct video URLs or supported platform links from YouTube, X/Twitter, TikTok, Vimeo, Dailymotion, Reddit, Instagram, Facebook, Streamable, or Twitch. Choose whether to download files only or also add them to the storyboard.</p><textarea id="url-input" placeholder="https://example.com/video.mp4\nhttps://www.tiktok.com/...">${state.urls.join('\n')}</textarea><div class="url-actions"><button class="button accent" id="queue-urls">Download &amp; add</button><button class="button accent" id="download-only">Download only</button><button class="button ghost" id="download-urls">Retry</button><button class="button ghost" id="clear-urls">Clear</button></div><div class="queue">${state.urls.length ? state.urls.map((url, i) => `<div><span class="queue-number">${String(i + 1).padStart(2, '0')}</span><span>${esc(url)}</span><span class="queued">Ready to download</span></div>`).join('') : '<div class="empty">No URLs queued yet.</div>'}</div></section>

          <section class="card export-card"><div class="section-kicker">04 / EXPORT SETUP</div><h3>Output settings</h3><div class="form-grid"><label>ASPECT<select id="ratio"><option value="shorts_9x16" ${state.ratio === 'shorts_9x16' ? 'selected' : ''}>9:16 Shorts</option><option value="landscape_16x9" ${state.ratio === 'landscape_16x9' ? 'selected' : ''}>16:9 Landscape</option></select></label><label>OVERLAY<select id="overlay"><option value="title_and_rank" ${state.overlay === 'title_and_rank' ? 'selected' : ''}>Title + rank</option><option value="rank_only" ${state.overlay === 'rank_only' ? 'selected' : ''}>Rank only</option><option value="none" ${state.overlay === 'none' ? 'selected' : ''}>None</option></select></label></div><div class="export-note"><span>i</span><div><strong>Browser video export</strong><br />Selected local clips are combined in this browser and downloaded as a WebM video. Nothing is uploaded.</div></div><button class="button export-button" id="export">Download video <span>↗</span></button></section>
        </aside>
      </main>
      <footer><span class="live-dot"></span>${esc(state.notice)}<span class="footer-right">${state.slots.filter((item) => item.file).length}/${state.slots.length} local clips attached</span></footer>
    </div>`
  bindEvents()
}

function bindEvents() {
  $('#count').addEventListener('change', (event) => {
    const next = Math.max(1, Math.min(20, Number(event.target.value) || 5))
    const current = state.slots
    if (next > current.length) state.slots = [...Array.from({ length: next - current.length }, (_, i) => newSlot(next - i)), ...current]
    else if (next < current.length) state.slots = current.slice(current.length - next)
    state.selected = 0
    render()
  })
  $('#prefix').addEventListener('change', (event) => { state.prefix = event.target.value; render() })
  $('#topic').addEventListener('change', (event) => { state.topic = event.target.value; render() })
  $('#ratio').addEventListener('change', (event) => { state.ratio = event.target.value; render() })
  $('#overlay').addEventListener('change', (event) => { state.overlay = event.target.value; render() })
  document.querySelectorAll('[data-select]').forEach((button) => button.addEventListener('click', () => { state.selected = Number(button.dataset.select); render() }))
  $('#move-up').addEventListener('click', () => { if (state.selected > 0) { [state.slots[state.selected - 1], state.slots[state.selected]] = [state.slots[state.selected], state.slots[state.selected - 1]]; state.selected -= 1; render() } })
  $('#move-down').addEventListener('click', () => { if (state.selected < state.slots.length - 1) { [state.slots[state.selected + 1], state.slots[state.selected]] = [state.slots[state.selected], state.slots[state.selected + 1]]; state.selected += 1; render() } })
  $('#reset-order').addEventListener('click', () => { state.slots.sort((a, b) => b.rank - a.rank); state.selected = 0; render() })
  $('#slot-file').addEventListener('change', (event) => { if (event.target.files[0]) attachFiles([event.target.files[0]], state.selected) })
  $('#batch-files').addEventListener('change', (event) => attachFiles([...event.target.files]))
  $('#drop-zone').addEventListener('dragover', (event) => { event.preventDefault(); $('#drop-zone').classList.add('dragging') })
  $('#drop-zone').addEventListener('dragleave', () => $('#drop-zone').classList.remove('dragging'))
  $('#drop-zone').addEventListener('drop', (event) => { event.preventDefault(); $('#drop-zone').classList.remove('dragging'); attachFiles([...event.dataTransfer.files].filter((file) => file.type.startsWith('video/'))) })
  $('#clear-file').addEventListener('click', () => { state.slots[state.selected].file = null; state.slots[state.selected].path = ''; state.notice = 'Selected clip cleared.'; render() })
  $('#apply-slot').addEventListener('click', applySlot)
  $('#queue-urls').addEventListener('click', () => { const values = addInputUrlsToQueue(); if (values.length) downloadQueuedUrls(true) })
  $('#download-only').addEventListener('click', () => { const values = addInputUrlsToQueue(); if (values.length) downloadQueuedUrls(false) })
  $('#download-urls').addEventListener('click', () => downloadQueuedUrls(true))
  $('#clear-urls').addEventListener('click', () => { state.urls = []; render() })
  $('#save-template').addEventListener('click', saveTemplate)
  $('#load-template').addEventListener('change', loadTemplate)
  $('#export').addEventListener('click', exportVideo)
}

function attachFiles(files, startIndex = state.selected) {
  files.forEach((file, offset) => {
    const index = startIndex + offset
    if (!state.slots[index]) return
    const item = state.slots[index]
    item.file = file
    item.path = file.name
    const objectUrl = URL.createObjectURL(file)
    const video = document.createElement('video')
    video.preload = 'metadata'
    video.onloadedmetadata = () => { if (video.duration && item.end > video.duration) item.end = Number(video.duration.toFixed(2)); URL.revokeObjectURL(objectUrl); render() }
    video.src = objectUrl
  })
  state.selected = Math.min(startIndex, state.slots.length - 1)
  state.notice = `${files.length} local video${files.length > 1 ? 's' : ''} attached.`
  render()
}

function addInputUrlsToQueue() {
  const values = $('#url-input').value.match(/https?:\/\/[^\s,]+/gi) || []
  state.urls = [...new Set([...state.urls, ...values.map((url) => url.replace(/[.,;!?)]$/, ''))])]
  state.notice = `${values.length} URL(s) found. Downloading now…`
  render()
  return values
}

async function downloadQueuedUrls(addToStoryboard = true) {
  if (!state.urls.length) {
    state.notice = 'Add at least one URL to the queue first.'
    render()
    return
  }
  const button = addToStoryboard ? $('#download-urls') : $('#download-only')
  button.disabled = true
  button.textContent = 'Downloading…'
  const files = []
  const failed = []
  for (const url of state.urls) {
    let parsed
    try { parsed = new URL(url) } catch { failed.push(`${url} (invalid URL)`); continue }
    const host = parsed.hostname.toLowerCase()
    try {
      const serverDownload = SERVER_DOWNLOAD_HOSTS.some((allowed) => host === allowed || host.endsWith(`.${allowed}`))
      const response = serverDownload
        ? await fetch('/api/download', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url }) })
        : await fetch(url)
      if (!response.ok) {
        let message = `HTTP ${response.status}`
        try { message = (await response.json()).error || message } catch {}
        throw new Error(message)
      }
      const blob = await response.blob()
      if (!blob.type.startsWith('video/')) throw new Error('URL did not return a video file')
      const headerName = response.headers.get('content-disposition')?.match(/filename="?([^";]+)"?/i)?.[1]
      const rawName = headerName || decodeURIComponent(parsed.pathname.split('/').pop() || `download-${files.length + 1}.mp4`)
      const name = rawName.replace(/[^a-z0-9._-]/gi, '_')
      if (addToStoryboard) files.push(new File([blob], name, { type: blob.type }))
      else download(blob, name, blob.type)
    } catch (error) {
      failed.push(`${url} (${error.message || 'download error'})`)
    }
  }
  if (files.length) attachFiles(files, state.selected)
  const messages = []
  const downloadedCount = addToStoryboard ? files.length : state.urls.length - failed.length
  if (downloadedCount > 0) messages.push(`${downloadedCount} video${downloadedCount === 1 ? '' : 's'} downloaded${addToStoryboard ? ' and added' : ''}`)
  if (failed.length) messages.push(`${failed.length} URL${failed.length === 1 ? '' : 's'} failed: ${failed[0].slice(0, 220)}`)
  if (downloadedCount > 0 && !failed.length) state.urls = []
  state.notice = messages.join('. ') || 'No downloadable videos found.'
  render()
}

function applySlot() {
  const item = state.slots[state.selected]
  try {
    const start = parseTime($('#start').value)
    const end = parseTime($('#end').value)
    if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || end <= start) throw new Error('End must be greater than start')
    item.start = Number(start.toFixed(2)); item.end = Number(end.toFixed(2)); item.caption = $('#caption').value.trim(); state.notice = `Slot #${item.rank} updated.`; render()
  } catch { state.notice = 'Time range is invalid. Use seconds or MM:SS.'; render() }
}

function templateData() {
  return { clip_count: state.slots.length, prefix: state.prefix, topic: state.topic, ratio: state.ratio, overlay: state.overlay, slots: state.slots.map(({ rank, path, start, end, caption }) => ({ rank, path, start, end, caption })) }
}

function saveTemplate() { download(JSON.stringify(templateData(), null, 2), 'video-combiner-template.json', 'application/json'); state.notice = 'Template JSON downloaded.'; render() }
function loadTemplate(event) { const file = event.target.files[0]; if (!file) return; const reader = new FileReader(); reader.onload = () => { try { const data = JSON.parse(reader.result); state.prefix = data.prefix || 'Top'; state.topic = data.topic || 'highlights'; state.ratio = data.ratio || 'shorts_9x16'; state.overlay = data.overlay || 'title_and_rank'; state.slots = (data.slots || []).map((slot) => ({ ...newSlot(slot.rank || 1), ...slot, file: null })); state.selected = 0; state.notice = 'Template loaded. Re-attach local videos to restore media.'; render() } catch { state.notice = 'Could not read that template JSON.'; render() } }; reader.readAsText(file) }
async function exportVideo() {
  const clips = state.slots.filter((slot) => slot.file)
  if (!clips.length) {
    state.notice = 'Attach at least one local video before exporting.'
    render()
    return
  }
  if (!window.MediaRecorder || !HTMLCanvasElement.prototype.captureStream) {
    state.notice = 'This browser cannot export video. Try the latest Chrome, Edge, or Firefox.'
    render()
    return
  }

  const button = $('#export')
  button.disabled = true
  button.innerHTML = 'Rendering video… <span>⌛</span>'
  state.notice = `Rendering ${clips.length} clip${clips.length === 1 ? '' : 's'} in your browser…`
  const urls = clips.map((slot) => ({ slot, url: URL.createObjectURL(slot.file) }))
  let audioContext = null
  try {
    const portrait = state.ratio === 'shorts_9x16'
    const width = portrait ? 720 : 1280
    const height = portrait ? 1280 : 720
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const context = canvas.getContext('2d')
    const video = document.createElement('video')
    video.playsInline = true
    video.muted = false
    video.preload = 'auto'
    const canvasStream = canvas.captureStream(30)
    const mediaStream = new MediaStream(canvasStream.getVideoTracks())
    audioContext = new AudioContext()
    const audioSource = audioContext.createMediaElementSource(video)
    const audioDestination = audioContext.createMediaStreamDestination()
    audioSource.connect(audioDestination)
    mediaStream.addTrack(audioDestination.stream.getAudioTracks()[0])
    await audioContext.resume()
    const mimeType = ['video/webm;codecs=vp9,opus', 'video/webm;codecs=vp8,opus', 'video/webm'].find((type) => MediaRecorder.isTypeSupported(type))
    if (!mimeType) throw new Error('WebM recording is not supported by this browser.')
    const recorder = new MediaRecorder(mediaStream, { mimeType, videoBitsPerSecond: 6_000_000 })
    const chunks = []
    recorder.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data) }
    const stopped = new Promise((resolve, reject) => { recorder.onstop = resolve; recorder.onerror = () => reject(new Error('Video recording failed.')) })
    recorder.start(250)

    for (let index = 0; index < urls.length; index += 1) {
      const { slot, url } = urls[index]
      video.src = url
      await new Promise((resolve, reject) => { video.onloadedmetadata = resolve; video.onerror = () => reject(new Error(`Could not read ${slot.file.name}.`)) })
      const start = Math.max(0, Math.min(slot.start, video.duration || slot.start))
      const end = Math.max(start + 0.05, Math.min(slot.end, video.duration || slot.end))
      video.currentTime = start
      await new Promise((resolve) => { video.onseeked = resolve })
      await video.play()
      while (!video.ended && video.currentTime < end) {
        drawVideoFrame(context, video, width, height, slot, index)
        await new Promise((resolve) => requestAnimationFrame(resolve))
      }
      video.pause()
    }
    recorder.stop()
    await stopped
    download(new Blob(chunks, { type: mimeType }), `${safeFilename(title())}.webm`, mimeType)
    state.notice = 'Video downloaded successfully.'
  } catch (error) {
    state.notice = error.message || 'Video export failed.'
  } finally {
    if (audioContext) await audioContext.close()
    urls.forEach(({ url }) => URL.revokeObjectURL(url))
    render()
  }
}

function drawVideoFrame(context, video, width, height, slot, index) {
  context.fillStyle = '#08070d'
  context.fillRect(0, 0, width, height)
  const scale = Math.max(width / video.videoWidth, height / video.videoHeight)
  const drawWidth = video.videoWidth * scale
  const drawHeight = video.videoHeight * scale
  context.drawImage(video, (width - drawWidth) / 2, (height - drawHeight) / 2, drawWidth, drawHeight)
  if (state.overlay === 'none') return
  context.save()
  context.shadowColor = 'rgba(0,0,0,.8)'
  context.shadowBlur = 12
  context.fillStyle = '#fff'
  context.font = '700 42px system-ui, sans-serif'
  context.fillText(state.overlay === 'rank_only' ? `#${slot.rank}` : title(), 36, 64)
  context.font = '700 34px system-ui, sans-serif'
  context.fillText(`#${slot.rank}`, 36, height - 72)
  if (slot.caption) {
    context.font = '600 28px system-ui, sans-serif'
    context.fillText(slot.caption, 36, height - 32)
  }
  context.restore()
}

function safeFilename(value) { return value.replace(/[^a-z0-9]+/gi, '-').replace(/^-|-$/g, '').toLowerCase() || 'video-combiner' }

function exportManifest() { const payload = { ...templateData(), generated_at: new Date().toISOString(), browser_files: state.slots.filter((slot) => slot.file).map((slot) => slot.file.name), note: 'This browser manifest preserves the edit plan.' }; download(JSON.stringify(payload, null, 2), 'video-combiner-project.json', 'application/json') }
function download(content, filename, type) { const blob = content instanceof Blob ? content : new Blob([content], { type }); const url = URL.createObjectURL(blob); const link = document.createElement('a'); link.href = url; link.download = filename; link.style.display = 'none'; document.body.appendChild(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000) }

initSlots()
render()
