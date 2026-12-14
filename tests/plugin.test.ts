/**
 * Jev Panel desktop-half smoke tests (vitest, jsdom).
 * Copy procedure per the desktop-plugins skill: the plugin file is imported
 * from the repo's desktop/ dir directly; @hermes/plugin-sdk is mocked.
 */
import { describe, expect, it, vi } from 'vitest'
import { jsx } from 'react/jsx-runtime'

const registered: any[] = []

vi.mock('@hermes/plugin-sdk', () => ({
  Button: (props: any) => null,
  cn: (...xs: any[]) => xs.filter(Boolean).join(' '),
  host: { navigate: vi.fn() },
  PALETTE_AREA: 'palette',
  ROUTES_AREA: 'routes',
  SIDEBAR_NAV_AREA: 'sidebarNav',
  Switch: (props: any) => null,
  Tip: (props: any) => null,
  useQuery: () => ({ data: null, isLoading: true, isFetching: false }),
  useQueryClient: () => ({ invalidateQueries: vi.fn() }),
}))

vi.mock('react', async () => {
  const react = await vi.importActual<typeof import('react')>('react')
  return { ...react, useState: (v: any) => [v, vi.fn()] }
})

const ctx = { rest: vi.fn(), register: vi.fn(), i18n: { register: vi.fn() } }

describe('hermes-jev-panel desktop half', () => {
  it('registers page, sidebar nav and palette command', async () => {
    const plugin = (await import('../desktop/plugin.js')).default
    expect(plugin.id).toBe('hermes-jev-panel')
    plugin.register(ctx)
    expect(ctx.register).toHaveBeenCalledTimes(3)
  })
})
