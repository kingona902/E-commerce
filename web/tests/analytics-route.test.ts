import { flushPromises, mount } from '@vue/test-utils'
import ElementPlus from 'element-plus'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import App from '../src/App.vue'

vi.mock('../src/features/AnalyticsChart.vue', () => ({ default: { template: '<div />' } }))
afterEach(() => vi.unstubAllGlobals())

it('mounts the fifth workspace and links pending rows to their source records', async () => {
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:workspace?', component: { template: '<div />' } }] })
  await router.push('/analytics')
  const responses: Record<string, unknown> = {
    '/demo': { run_id: 'run-1' },
    '/auth/session': { authenticated: true },
    '/metrics': {},
    '/analytics': {
      calculation_version: 'v2.0', totals: {}, funnel: [], channels: [], tasks: [],
      pending: { human_todos: 1, unfollowed_effective: 1, human_todo_ids: ['todo-1'], unfollowed_lead_ids: ['lead-1'] },
    },
    '/human-todos': [{ id: 'todo-1', conversation_id: 'conversation-1' }],
  }
  vi.stubGlobal('fetch', vi.fn(async (url: string) => ({
    ok: true, json: async () => ({ data: responses[url.slice('/api/v1'.length)] ?? [], meta: { run_id: 'run-1', data_revision: 1 } }),
  })))
  const wrapper = mount(App, { global: { plugins: [router, ElementPlus] } })
  try {
    await vi.waitFor(async () => {
      await flushPromises()
      expect(wrapper.get('[aria-label="查看关联咨询 todo-1"]').attributes('href')).toBe('/conversations?conversation=conversation-1')
    })
    expect(wrapper.findAll('nav a')).toHaveLength(5)
    expect(wrapper.get('nav [aria-current="page"]').text()).toContain('经营分析')
    expect(wrapper.get('[aria-label="查看线索与联系许可 lead-1"]').attributes('href')).toBe('/conversations?lead=lead-1')
  } finally {
    wrapper.unmount()
  }
})
