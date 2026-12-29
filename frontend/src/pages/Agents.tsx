import { Check, Copy, KeyRound } from 'lucide-react'
import { useEffect, useState } from 'react'
import { DeleteButton, Notice, useError } from '../components/ui'
import { api, when } from '../lib/api'
import { useStore } from '../lib/store'

type Permission = 'speak' | 'transcribe' | 'dub'
type Key = { id: string; name: string; prefix: string; permissions: Permission[]; voice_ids: string[] | null; uses: number; created_at: string; last_used_at: string | null }
type Overview = { enabled: boolean; url: string; usual_port: boolean; command: string; script: string; keys: Key[] }

const CAN: { id: Permission; label: string; note: string }[] = [
  { id: 'speak', label: 'Speak', note: 'Read any text aloud in your cloned voices.' },
  { id: 'transcribe', label: 'Transcribe', note: 'Open audio and video files on this computer and read what is said.' },
  { id: 'dub', label: 'Dub', note: 'Open audio and video files on this computer and replace the voice.' },
]
const PLACEHOLDER = 'YOUR_KURAL_KEY'

export default function Agents() {
  const { voices } = useStore()
  const { error, attempt } = useError()
  const [o, setO] = useState<Overview | null>(null)
  const [made, setMade] = useState<{ name: string; key: string } | null>(null)
  const load = async () => setO(await api.get<Overview>('/agents'))
  // Keep checking, so "last used" shows by itself that an agent has connected
  useEffect(() => {
    attempt(load)
    const t = setInterval(() => { load().catch(() => {}) }, 5000)
    return () => clearInterval(t)
  }, [])
  if (!o) return error ? <Notice>{error}</Notice> : null

  const about = (k: Key) => {
    const can = CAN.filter((c) => k.permissions.includes(c.id)).map((c) => c.label.toLowerCase()).join(', ')
    const names = k.voice_ids?.map((id) => voices.find((v) => v.id === id)?.name).filter(Boolean)
    return `Can ${can}. ${names ? `Voices: ${names.join(', ') || 'none left'}.` : 'Every voice.'}`
  }

  return (
    <>
      <header className="page-head"><div><h1>Agents</h1><p>Let Claude, ChatGPT, Antigravity and other AI agents speak, transcribe and dub with your cloned voices, through MCP.</p></div></header>
      {error && <Notice>{error}</Notice>}

      <label className="check switch">
        <input type="checkbox" role="switch" checked={o.enabled} onChange={(e) => {
          const enabled = e.target.checked
          setO({ ...o, enabled })
          attempt(async () => { await api.put('/agents/enabled', { enabled }); await load() })
        }} />
        <span><strong>Allow agents to connect</strong><small>{o.enabled ? 'Agents with a key can use Kural while it is open.' : 'No agent can use Kural, even with a key.'}</small></span>
      </label>
      {!o.usual_port && <Notice tone="warn">Kural’s usual port is taken by another program, so agents that connect by address will not find it. Close the other program, or restart the computer.</Notice>}

      {o.enabled && (
        <>
          <section>
            <h2>Keys</h2>
            {!o.keys.length && <p className="empty">Make a key for each agent. You can then see which one used Kural, and stop one without affecting the others.</p>}
            <ul className="keys">
              {o.keys.map((k) => (
                <li key={k.id}>
                  <KeyRound size={20} />
                  <div><strong>{k.name}</strong> <code>{k.prefix}…</code><small>{about(k)}</small></div>
                  <span>{k.last_used_at ? `Last used ${when(k.last_used_at)}` : 'Not used yet'}{k.uses > 0 && `, ${k.uses} ${k.uses === 1 ? 'job' : 'jobs'}`}</span>
                  <DeleteButton what={`the key for ${k.name}`} onDelete={() => attempt(async () => { await api.del(`/agents/keys/${k.id}`); await load() })} />
                </li>
              ))}
            </ul>
          </section>
          {made
            ? <NewKey made={made} onDone={() => setMade(null)} />
            : <KeyForm onMade={(m) => { setMade(m); attempt(load) }} />}
          <Guide o={o} apiKey={made?.key ?? PLACEHOLDER} />
        </>
      )}
    </>
  )
}

function KeyForm({ onMade }: { onMade: (m: { name: string; key: string }) => void }) {
  const { voices } = useStore()
  const { error, attempt } = useError()
  const [name, setName] = useState('')
  const [can, setCan] = useState<Permission[]>(['speak'])
  const [all, setAll] = useState(true)
  const [chosen, setChosen] = useState<string[]>([])
  const flip = <T,>(list: T[], x: T) => (list.includes(x) ? list.filter((y) => y !== x) : [...list, x])
  return (
    <form className="stack key-form" onSubmit={(e) => {
      e.preventDefault()
      attempt(async () => {
        const r = await api.post<{ key: string }>('/agents/keys', { name, permissions: can, voice_ids: all ? null : chosen })
        onMade({ name, key: r.key })
      })
    }}>
      <h2>Make a key</h2>
      <label className="field"><span>Which agent is it for?</span>
        <input required maxLength={60} placeholder="Claude" list="agent-names" value={name} onChange={(e) => setName(e.target.value)} />
        <datalist id="agent-names">{GUIDES.map((g) => <option key={g.id} value={g.label} />)}</datalist>
      </label>
      <fieldset className="choice"><legend>What may it do?</legend>
        {CAN.map((c) => (
          <label key={c.id}><input type="checkbox" checked={can.includes(c.id)} onChange={() => setCan(flip(can, c.id))} /><span><strong>{c.label}</strong><small>{c.note}</small></span></label>
        ))}
      </fieldset>
      <fieldset className="choice"><legend>Which voices may it use?</legend>
        <label><input type="radio" checked={all} onChange={() => setAll(true)} /><span>Every voice, including ones you add later</span></label>
        <label><input type="radio" checked={!all} onChange={() => setAll(false)} /><span>Only these</span></label>
        {!all && <div className="sub">{voices.map((v) => (
          <label key={v.id}><input type="checkbox" checked={chosen.includes(v.id)} onChange={() => setChosen(flip(chosen, v.id))} /><span>{v.name}</span></label>
        ))}</div>}
      </fieldset>
      {error && <Notice>{error}</Notice>}
      <div className="actions"><button disabled={!name.trim() || !can.length || (!all && !chosen.length)}>Make key</button></div>
    </form>
  )
}

function NewKey({ made, onDone }: { made: { name: string; key: string }; onDone: () => void }) {
  return (
    <section className="new-key">
      <h2>Key for {made.name}</h2>
      <p>Copy it now. Kural does not keep it, so it cannot be shown again. Anyone who has it, and can reach this computer, can use your voices. The steps below already include it.</p>
      <Snippet text={made.key} />
      <div className="actions"><button className="secondary" onClick={onDone}>I have copied it</button></div>
    </section>
  )
}

export function Snippet({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <div className="snippet">
      <pre>{text}</pre>
      <button type="button" className="secondary small" onClick={async () => {
        await navigator.clipboard.writeText(text)
        setCopied(true)
        setTimeout(() => setCopied(false), 1500)
      }}>{copied ? <Check size={16} /> : <Copy size={16} />} {copied ? 'Copied' : 'Copy'}</button>
    </div>
  )
}

const json = (x: unknown) => JSON.stringify(x, null, 2)
type Ctx = { o: Overview; k: string }
const byCommand = ({ o, k }: Ctx) => ({ command: o.command, args: [o.script], env: { KURAL_API_KEY: k } })
const headers = (k: string) => ({ Authorization: `Bearer ${k}` })

const GUIDES: { id: string; label: string; steps: (c: Ctx) => React.ReactNode }[] = [
  {
    id: 'claude', label: 'Claude', steps: (c) => (
      <>
        <li>In the Claude desktop app, open Settings, then Developer, then Edit Config.</li>
        <li>Add this to the file. If it already has <code>mcpServers</code>, add only the <code>kural</code> part inside it.<Snippet text={json({ mcpServers: { kural: byCommand(c) } })} /></li>
        <li>Quit Claude completely and open it again.</li>
      </>
    ),
  },
  {
    id: 'claude-code', label: 'Claude Code', steps: ({ o, k }) => (
      <li>Run this in a terminal:<Snippet text={`claude mcp add --scope user --transport http kural ${o.url} --header "Authorization: Bearer ${k}"`} /></li>
    ),
  },
  {
    id: 'chatgpt', label: 'ChatGPT', steps: ({ o, k }) => (
      <>
        <li>ChatGPT runs on the internet and cannot reach your computer directly. OpenAI’s Secure MCP Tunnel connects the two. Open <a href="https://platform.openai.com/settings/organization/tunnels" target="_blank" rel="noreferrer">your OpenAI tunnel settings</a>, create a tunnel, and download <code>tunnel-client</code> there. You also need an OpenAI API key that may use tunnels.</li>
        <li>Run these in a terminal, with your own OpenAI key and tunnel id. Keep the last one running while you use Kural in ChatGPT.
          <Snippet text={[
            o.command.includes('\\') ? '$env:CONTROL_PLANE_API_KEY="YOUR_OPENAI_KEY"' : 'export CONTROL_PLANE_API_KEY="YOUR_OPENAI_KEY"',
            `tunnel-client init --sample sample_mcp_stdio_local --profile kural --tunnel-id YOUR_TUNNEL_ID --mcp-command '"${o.command}" "${o.script}" --key ${k}'`,
            'tunnel-client run --profile kural',
          ].join('\n')} /></li>
        <li>In ChatGPT, open <a href="https://chatgpt.com/plugins" target="_blank" rel="noreferrer">Plugins</a>, select the plus button, then Add custom MCP server. Under Connection choose Tunnel, pick yours, and choose no authentication, because the key is already in the command.</li>
        <li>This needs a ChatGPT plan that allows custom MCP servers. </li>
      </>
    ),
  },
  {
    id: 'antigravity', label: 'Antigravity', steps: ({ o, k }) => (
      <>
        <li>Open the file <code>mcp_config.json</code> in the folder <code>.gemini/config</code> in your home folder.</li>
        <li>Add this. If it already has <code>mcpServers</code>, add only the <code>kural</code> part inside it.<Snippet text={json({ mcpServers: { kural: { serverUrl: o.url, headers: headers(k) } } })} /></li>
        <li>In Antigravity, refresh the MCP servers list.</li>
      </>
    ),
  },
  {
    id: 'codex', label: 'Codex', steps: ({ o, k }) => (
      <li>Add this to <code>.codex/config.toml</code> in your home folder, then restart Codex:<Snippet text={`[mcp_servers.kural]\nurl = "${o.url}"\nhttp_headers = { Authorization = "Bearer ${k}" }\ntool_timeout_sec = 120`} /></li>
    ),
  },
  {
    id: 'cursor', label: 'Cursor', steps: ({ o, k }) => (
      <li>Add this to <code>.cursor/mcp.json</code> in your home folder:<Snippet text={json({ mcpServers: { kural: { url: o.url, headers: headers(k) } } })} /></li>
    ),
  },
  {
    id: 'vscode', label: 'VS Code', steps: ({ o, k }) => (
      <li>Add this to <code>.vscode/mcp.json</code> in your project. Leave that file out of git, because it holds your key.<Snippet text={json({ servers: { kural: { type: 'http', url: o.url, headers: headers(k) } } })} /></li>
    ),
  },
  {
    id: 'other', label: 'Other', steps: (c) => (
      <>
        <li>If the agent takes an address, use this one with the key as a bearer token (Streamable HTTP):<Snippet text={`${c.o.url}\nAuthorization: Bearer ${c.k}`} /></li>
        <li>If it starts a command instead:<Snippet text={json(byCommand(c))} /></li>
        <li>Without MCP, your own scripts can use the same key:<Snippet text={`curl ${c.o.url.replace('/mcp', '/agent/v1/speech')} -H "Authorization: Bearer ${c.k}" -H "Content-Type: application/json" -d '{"voice": "Name of a voice", "text": "Hello"}'`} /></li>
      </>
    ),
  },
]

function Guide({ o, apiKey }: { o: Overview; apiKey: string }) {
  const [id, setId] = useState(GUIDES[0].id)
  const guide = GUIDES.find((g) => g.id === id)!
  return (
    <section>
      <h2>Connect an agent</h2>
      {apiKey === PLACEHOLDER && <p className="hint">Replace {PLACEHOLDER} with your key, or make a new key and it is filled in for you.</p>}
      <div className="tabs" role="tablist">
        {GUIDES.map((g) => <button key={g.id} role="tab" aria-selected={g.id === id} onClick={() => setId(g.id)}>{g.label}</button>)}
      </div>
      <ol className="steps" key={id}>{guide.steps({ o, k: apiKey })}</ol>
      <p className="hint">Whatever an agent writes or reads, transcripts included, goes to the company that runs it. The audio stays on this computer unless the agent asks for the sound itself.</p>
      <p className="hint">Keep Kural open while an agent uses it. Then ask, for example: “Use Kural to say good morning in my voice.”</p>
    </section>
  )
}
