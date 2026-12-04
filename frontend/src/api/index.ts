// Named aliases over the generated schema. Regenerate types.ts with `npm run gen-types`.
import type { components } from './types'

export type DocumentStatus = components['schemas']['DocumentSummary']['status']
export type PageStatus = components['schemas']['PageSummary']['status']
export type UploadAccepted = components['schemas']['UploadAccepted']
export type DocumentSummary = components['schemas']['DocumentSummary']
export type DocumentList = components['schemas']['DocumentList']
export type DocumentDetail = components['schemas']['DocumentDetail']
export type PageSummary = components['schemas']['PageSummary']
export type SearchHit = components['schemas']['SearchHit']
export type SearchResponse = components['schemas']['SearchResponse']
export type PageDetail = components['schemas']['PageDetail']
export type Span = components['schemas']['Span']
