import { useState, useEffect, useCallback } from 'react'
import { productsAPI, filterTestProducts, type Product } from '../api/client'

export interface UseProductsOptions {
  /** Filter to only active products (default: false) */
  activeOnly?: boolean
  /** Include rider products (default: true) */
  includeRiders?: boolean
  /** Include test products (default: false) */
  includeTestProducts?: boolean
  /** Called when products are loaded */
  onLoaded?: (products: Product[]) => void
}

export interface UseProductsReturn {
  products: Product[]
  productMap: Record<string, Product>
  loading: boolean
  error: string | null
  reload: () => Promise<void>
}

/**
 * Shared hook for loading products consistently across pages.
 * Ensures ProductConfigPage and EvaluatePage show the same product list.
 */
export function useProducts(options: UseProductsOptions = {}): UseProductsReturn {
  const {
    activeOnly = false,
    includeRiders = true,
    includeTestProducts = false,
    onLoaded,
  } = options

  const [products, setProducts] = useState<Product[]>([])
  const [productMap, setProductMap] = useState<Record<string, Product>>({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      // Backend does test product filtering via exclude_test param
      const res = await productsAPI.list({ exclude_test: !includeTestProducts })
      const rawData = (Array.isArray(res.data) ? res.data : (res.data.products ?? [])) as Product[]

      // Client-side filter as fallback (and for any products backend missed)
      let filtered = includeTestProducts ? rawData : filterTestProducts(rawData)

      // Filter by active status
      if (activeOnly) {
        filtered = filtered.filter(p => p.is_active !== false)
      }

      // Filter riders
      if (!includeRiders) {
        filtered = filtered.filter(p => p.product_type !== 'rider' && p.category !== 'RIDER')
      }

      // Build map for O(1) lookups
      const map: Record<string, Product> = {}
      for (const p of filtered) {
        const code = p.product_code
        if (code) map[code] = p
      }

      setProducts(filtered)
      setProductMap(map)
      onLoaded?.(filtered)
    } catch (e: any) {
      const msg = e?.response?.data?.detail || e?.message || 'Failed to load products'
      setError(msg)
      setProducts([])
      setProductMap({})
    } finally {
      setLoading(false)
    }
  }, [activeOnly, includeRiders, includeTestProducts, onLoaded])

  useEffect(() => {
    load()
  }, [load])

  return { products, productMap, loading, error, reload: load }
}