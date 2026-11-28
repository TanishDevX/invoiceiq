import React, { createContext, useContext, useEffect, useState } from 'react'
import { getMeta } from './api'

const MetaContext = createContext(null)

export function MetaProvider({ children }) {
  const [meta, setMeta] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    getMeta()
      .then(setMeta)
      .catch(err => setError(err.message))
  }, [])

  return (
    <MetaContext.Provider value={{ meta, error }}>
      {children}
    </MetaContext.Provider>
  )
}

export function useMeta() {
  return useContext(MetaContext)
}

// Pure helper: given meta.stages (array of {name,label,description})
// return an ordered array of stage definitions
export function getStageList(meta) {
  if (!meta) return []
  return meta.stages || []
}
