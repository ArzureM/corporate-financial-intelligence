import { revisionHeader, sourceFetch } from './source'
import { checkFinancialRead } from './contracts'

type Slot = { start: () => void; priority: number }
const queue: Slot[] = []
let active = 0

function fillSlots() {
  while (active < 2 && queue.length) queue.shift()?.start()
}

async function inSlot<T>(priority: number, signal: AbortSignal, run: () => Promise<T>): Promise<T> {
  let slot: Slot
  await new Promise<void>((resolve, reject) => {
    signal.throwIfAborted()
    const cancel = () => {
      queue.splice(queue.indexOf(slot), 1)
      reject(signal.reason)
    }
    slot = {
      priority,
      start() {
        signal.removeEventListener('abort', cancel)
        active++
        resolve()
      },
    }
    signal.addEventListener('abort', cancel, { once: true })
    queue.push(slot)
    queue.sort((left, right) => right.priority - left.priority)
    fillSlots()
  })
  try {
    signal.throwIfAborted()
    return await run()
  } finally {
    active--
    fillSlots()
  }
}

function delay(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    signal.throwIfAborted()
    const timer = window.setTimeout(() => {
      signal.removeEventListener('abort', cancel)
      resolve()
    }, ms)
    function cancel() {
      window.clearTimeout(timer)
      reject(signal.reason)
    }
    signal.addEventListener('abort', cancel, { once: true })
  })
}

function retryDelay(header: string | null, attempt: number) {
  const value = header?.trim()
  const server = !value ? 0 : /^\d+$/.test(value) ? Number(value) * 1000 : Date.parse(value) - Date.now()
  return Math.max(500 * 2 ** attempt, Number.isFinite(server) ? server : 0) + Math.random() * 250
}

type Shared = { promise: Promise<unknown>; users: number; controller: AbortController }
const pending = new Map<string, Shared>()

export function requestJson(url: string, { hosted, priority, revision }: {
  hosted: boolean; priority: number; revision?: string
}) {
  const key = url + '#' + (revision ?? '')
  let request = pending.get(key)
  if (!request) {
    const controller = new AbortController()
    const { signal } = controller
    const timer = window.setTimeout(() => controller.abort('timeout'), hosted ? 80000 : 35000)
    const promise = (async () => {
      for (let attempt = 0; ; attempt++) {
        let result: { data: unknown } | { wait: number }
        try {
          result = await inSlot(priority, signal, async () => {
            const response = await sourceFetch(url, revision, { signal })
            if (response.ok) {
              const data: unknown = await response.json()
              checkFinancialRead(url, data, response.headers.get(revisionHeader))
              return { data }
            }
            if ((response.status === 429 || response.status === 503) && attempt < 2) {
              const wait = retryDelay(response.headers.get('Retry-After'), attempt)
              await response.body?.cancel()
              return { wait }
            }
            if (response.status >= 500 && hosted && !response.headers.get('content-type')?.includes('application/json')) {
              throw new Error('The financial service may be starting or temporarily unavailable. Try again shortly.')
            }
            const payload = await response.json().catch(() => ({}))
            throw new Error(typeof payload.detail === 'string' ? payload.detail : 'Request failed (' + response.status + ').')
          })
        } catch (error) {
          if (signal.aborted || !(error instanceof TypeError) || attempt >= 2) throw error
          await delay(retryDelay(null, attempt), signal)
          continue
        }
        if ('data' in result) return result.data
        await delay(Math.min(result.wait, 80000), signal)
      }
    })().catch(error => {
      if (signal.reason === 'timeout') {
        throw new Error(hosted ? 'The financial service is taking longer than expected. Try again shortly.' : 'The request timed out.')
      }
      if (hosted && (error instanceof TypeError || error instanceof SyntaxError) && !signal.aborted) {
        throw new Error('Unable to load data from the financial service. Check your connection and try again.')
      }
      throw error
    }).finally(() => {
      window.clearTimeout(timer)
      if (pending.get(key)?.controller === controller) pending.delete(key)
    })
    request = { controller, promise, users: 0 }
    pending.set(key, request)
  }

  const shared = request
  shared.users++
  return {
    promise: shared.promise,
    release() {
      shared.users--
      window.setTimeout(() => {
        if (shared.users || pending.get(key) !== shared) return
        pending.delete(key)
        shared.controller.abort()
      }, 0)
    },
  }
}
