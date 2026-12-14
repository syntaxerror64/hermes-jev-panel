/**
 * Jev Panel — settings + local statistics for the hermes-jev plugin.
 *
 * Sidebar nav row (like the kanban entries) opens /jev-panel in the workspace
 * pane. Data: ctx.rest → /api/plugins/hermes-jev-panel (Python half reads
 * ~/.hermes/logs/jev-decisions.jsonl — hermes-jev's own decision log, no
 * prompt text — and writes jev/state.json switches).
 *
 * Plain ESM, loaded uncompiled — UI is jsx() calls, no JSX syntax.
 * Only these imports resolve: @hermes/plugin-sdk, react, react/jsx-runtime.
 */

import {
  Button,
  cn,
  host,
  PALETTE_AREA,
  ROUTES_AREA,
  SIDEBAR_NAV_AREA,
  Tip,
  useQuery,
  useQueryClient,
} from '@hermes/plugin-sdk'
import { useState } from 'react'
import { jsx, jsxs } from 'react/jsx-runtime'

const ID = 'hermes-jev-panel'
const API = '/api/plugins/hermes-jev-panel'

// The switches hermes-jev reads from jev/state.json (same names as /jev).
const SWITCHES = [
  { name: 'routing', label: 'Routing', values: ['off', 'shadow', 'on'], hint: 'switch models per turn' },
  { name: 'skills', label: 'Skill suggestions', values: ['off', 'on'], hint: 'suggest a skill per turn' },
  { name: 'screen', label: 'Web screening', values: ['off', 'shadow', 'on'], hint: 'withhold injected instructions' },
  { name: 'notice', label: 'Route notice', values: ['off', 'on'], hint: 'show the routed model on replies' },
]

const STATE_HUES = { on: '#22c55e', shadow: '#f59e0b', off: '#71717a' } // semantic state colors only

function useStats(hours = 24) {
  return useQuery({
    queryKey: ['jev-panel', 'stats', hours],
    queryFn: () => ctx.rest(`${API}/stats?hours=${hours}`),
    refetchInterval: 15_000,
    refetchIntervalInBackground: false,
    staleTime: 10_000,
    retry: 1,
  })
}

function StatRow({ label, value, hint }) {
  return jsxs('div', {
    className: 'flex items-baseline justify-between gap-2 py-1',
    children: [
      jsx('span', { className: 'text-(--ui-text-secondary)', children: label }),
      jsxs('span', {
        className: 'font-mono text-foreground',
        title: hint || undefined,
        children: [value, hint ? jsx('span', { className: 'ml-1 text-[0.6875rem] text-(--ui-text-quaternary)', children: hint }) : null],
      }),
    ],
  })
}

function StateDot({ value }) {
  const hue = STATE_HUES[value] || STATE_HUES.off
  return jsx('span', {
    className: 'inline-block size-2 rounded-full mr-1.5 align-middle',
    style: { backgroundColor: hue },
  })
}

function SwitchRow({ sw, state, onSet, saving }) {
  const value = state[sw.name] || 'off'
  const idx = sw.values.indexOf(value)
  return jsxs('div', {
    className: 'flex items-center justify-between gap-3 py-2',
    children: [
      jsxs('div', {
        children: [
          jsx('div', { className: 'text-foreground', children: sw.label }),
          jsx('div', { className: 'text-xs text-(--ui-text-tertiary)', children: sw.hint }),
        ],
      }),
      jsxs('div', { className: 'flex items-center gap-1', children: [
        jsx(StateDot, { value }),
        sw.values.map((v) =>
          jsx(Button, {
            key: v,
            variant: v === value ? 'secondary' : 'ghost',
            size: 'sm',
            disabled: saving,
            className: cn('h-7 px-2 font-mono text-xs', v === value && 'font-semibold'),
            onClick: () => onSet(sw.name, v),
            children: v,
          }, v)
        ),
      ]}),
    ],
  })
}

function Sparkline({ perDay }) {
  const days = Object.entries(perDay || {})
  if (days.length === 0) return jsx('div', { className: 'text-xs text-(--ui-text-quaternary)', children: 'no decisions logged yet' })
  const max = Math.max(...days.map(([, n]) => n), 1)
  return jsx('div', {
    className: 'flex h-12 items-end gap-1',
    children: days.map(([day, n]) =>
      jsx('div', {
        className: 'flex-1 rounded-t bg-(--ui-accent) opacity-70 min-h-[2px]',
        style: { height: `${Math.max(6, Math.round((n / max) * 100))}%` },
        title: `${day}: ${n}`,
      }, day)
    ),
  })
}

function PanelPage() {
  const qc = useQueryClient()
  const hours = 24
  const query = useStats(hours)
  const stats = query.data || null
  const state = (stats && stats.state) || {}
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState(null)

  async function setSwitch(name, value) {
    setSaving(true); setErr(null)
    try {
      await ctx.rest(`${API}/state`, { method: 'POST', body: { name, value } })
      await qc.invalidateQueries({ queryKey: ['jev-panel'] })
    } catch (e) {
      setErr(String(e && e.message || e))
    } finally {
      setSaving(false)
    }
  }

  const routing = (stats && stats.routing) || { decisions: 0, applied: 0, from: {}, to: {} }
  const screen = (stats && stats.screen) || { total: 0, flagged: 0 }
  const lat = (stats && stats.latency_ms) || { p50: 0, p90: 0, count: 0 }

  return jsxs('div', {
    className: 'mx-auto flex h-full w-full max-w-3xl flex-col gap-4 overflow-y-auto p-4 text-sm',
    children: [
      jsxs('div', { className: 'flex items-center gap-2', children: [
        jsx('h1', { className: 'text-base font-medium', children: 'Jev Panel' }),
        jsx('span', { className: 'text-xs text-(--ui-text-tertiary)', children: 'settings & local statistics for the hermes-jev plugin' }),
      ]}),

      // ---- settings ----
      jsx('section', {
        className: 'rounded-md border border-(--ui-stroke-secondary) p-3',
        children: [
          jsx('h2', { className: 'mb-1 text-xs font-medium uppercase tracking-wide text-(--ui-text-tertiary)', children: 'Switches' }),
          SWITCHES.map((sw) => jsx(SwitchRow, { sw, state, onSet: setSwitch, saving }, sw.name)),
          err ? jsx('div', { className: 'mt-1 text-xs text-red-500', children: err }) : null,
        ],
      }),

      // ---- statistics ----
      jsxs('section', {
        className: 'rounded-md border border-(--ui-stroke-secondary) p-3',
        children: [
          jsxs('h2', { className: 'mb-2 text-xs font-medium uppercase tracking-wide text-(--ui-text-tertiary)', children: [
            'Last 24h · ', jsx('button', {
              className: 'underline decoration-dotted hover:text-foreground',
              onClick: () => qc.invalidateQueries({ queryKey: ['jev-panel'] }),
              children: query.isFetching ? '…' : 'refresh',
            }),
          ]}),
          jsx(Sparkline, { perDay: stats && stats.per_day }),
          jsxs('div', { className: 'mt-2 grid grid-cols-2 gap-x-6', children: [
            jsx(StatRow, { label: 'Decisions', value: stats ? String(stats.total) : '—' }),
            jsx(StatRow, { label: 'Errors', value: stats ? String(stats.errors) : '—' }),
            jsx(StatRow, { label: 'Routed turns', value: `${routing.applied}/${routing.decisions}` }),
            jsx(StatRow, { label: 'Latency p50/p90', value: `${lat.p50}/${lat.p90} ms`, hint: `${lat.count} samples` }),
            jsx(StatRow, { label: 'Screened results', value: `${screen.flagged}/${screen.total} flagged` }),
            jsx(StatRow, { label: 'Profiles', value: stats && stats.profiles ? stats.profiles.join(', ') || '—' : '—' }),
          ]}),
          Object.keys(routing.to || {}).length > 0 ? jsxs('div', { className: 'mt-3', children: [
            jsx('div', { className: 'mb-1 text-xs text-(--ui-text-tertiary)', children: 'Routed to' }),
            jsx('div', { className: 'flex flex-wrap gap-1', children: Object.entries(routing.to).map(([model, n]) =>
              jsx('span', { className: 'rounded bg-(--ui-stroke-secondary) px-1.5 py-0.5 font-mono text-xs', children: `${model} ×${n}` }, model)
            )}),
          ]}) : null,
        ],
      }),

      // ---- recent decisions ----
      jsxs('section', {
        className: 'rounded-md border border-(--ui-stroke-secondary) p-3',
        children: [
          jsx('h2', { className: 'mb-2 text-xs font-medium uppercase tracking-wide text-(--ui-text-tertiary)', children: 'Recent decisions' }),
          jsx(RecentDecisions, {}),
        ],
      }),

      jsx('div', { className: 'pb-4 text-xs text-(--ui-text-quaternary)', children: 'Data is local: hermes-jev logs decisions (never prompt text) to ~/.hermes/logs/jev-decisions.jsonl; this panel only reads that file and writes the /jev switches.' }),
    ],
  })
}

function RecentDecisions() {
  const query = useQuery({
    queryKey: ['jev-panel', 'decisions'],
    queryFn: () => ctx.rest(`${API}/decisions?limit=12`),
    refetchInterval: 15_000,
    staleTime: 10_000,
    retry: 0,
  })
  const rows = (query.data && query.data.decisions) || []
  if (!query.isLoading && rows.length === 0) {
    return jsx('div', { className: 'text-xs text-(--ui-text-quaternary)', children: 'nothing yet — decisions appear as Jev handles turns' })
  }
  return jsx('div', {
    className: 'flex flex-col gap-1 font-mono text-xs',
    children: rows.slice().reverse().map((e, i) => jsxs('div', {
      className: 'flex items-baseline gap-2',
      children: [
        jsx('span', { className: 'text-(--ui-text-quaternary)', children: new Date((e.ts || 0) * 1000).toLocaleTimeString() }),
        jsx('span', { className: 'rounded bg-(--ui-stroke-secondary) px-1', children: e.kind }),
        jsx('span', { className: 'truncate text-(--ui-text-secondary)', children: summary(e) }),
      ],
    }, `${e.ts}-${i}`)),
  })
}

function summary(e) {
  if (e.kind === 'route') return `${e.from || '—'} → ${e.model || '—'} · conf ${e.confidence ?? '—'}${e.routed ? '' : ' · not applied'}`
  if (e.kind === 'route_effective') return `${e.requested_model || '—'} ⇒ ${e.effective_request_model || '—'}${e.applied ? '' : ' (unchanged)'}`
  if (e.kind === 'skill') return (e.picked && e.picked.length ? e.picked.join(', ') : 'no skill') + (e.latency_ms ? ` · ${e.latency_ms} ms` : '')
  if (e.kind === 'screen') return `${e.tool || ''} ${e.status || ''}${e.flagged ? ' · flagged' : ''}`
  if (e.kind === 'merged') return (e.picked || []).join(', ') || e.status
  return e.reason || e.status || ''
}

export default {
  id: ID,
  name: 'Jev Panel',
  register(ctx) {
    ctx.registerMany([
      {
        id: 'page',
        area: ROUTES_AREA,
        data: { path: '/jev-panel' },
        render: () => jsx(PanelPage, {}),
      },
      {
        id: 'nav',
        area: SIDEBAR_NAV_AREA,
        order: 76,
        data: { path: '/jev-panel', label: 'Jev Panel', codicon: 'circuit-board' },
      },
      {
        id: 'open',
        area: PALETTE_AREA,
        data: {
          id: 'hermes-jev-panel.open',
          label: 'Jev Panel: open settings & statistics',
          keywords: ['jev', 'routing', 'panel', 'settings', 'статистика', 'настройки'],
          run: () => host.navigate('/jev-panel'),
        },
      },
    ])
  },
}
