import { useCallback, useState } from 'react'
import type { ModelDraft } from './financial-modeling'
import type { ValuationDraft } from './valuation'

type Research = { model?: ModelDraft; valuation?: ValuationDraft }

// One tab, eight listing/issuer/close combinations. No browser storage or URL serialization.
export function useDraftBook(key: string) {
  const [entries, setEntries] = useState<ReadonlyMap<string, Research>>(() => new Map())
  const remember = useCallback((changes: Partial<Research>) => {
    setEntries(previous => {
      const next = new Map(previous)
      next.delete(key)
      next.set(key, { ...previous.get(key), ...changes })
      if (next.size > 8) next.delete(next.keys().next().value!)
      return next
    })
  }, [key])
  const saveModel = useCallback((model: ModelDraft) => remember({ model }), [remember])
  const saveValuation = useCallback((valuation: ValuationDraft) => remember({ valuation }), [remember])
  return { session: entries.get(key), saveModel, saveValuation }
}
