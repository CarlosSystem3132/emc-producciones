import { useEffect, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';
import { apiGet } from '../lib/api';
import type { GlobalSearchResult, UserOut } from '../lib/types';
import { PANEL_TEXT } from '../lib/panelText';

interface Props {
  user: UserOut;
  onSelect: (result: GlobalSearchResult) => void;
}

export default function GlobalSearch({ user, onSelect }: Props) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<GlobalSearchResult[]>([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  const [searchedQuery, setSearchedQuery] = useState('');
  const [activeIndex, setActiveIndex] = useState(-1);
  const container = useRef<HTMLDivElement>(null);
  const prefix = user.role === 'admin' ? '/v1/admin' : '/v1/exec';

  useEffect(() => {
    const value = query.trim();
    if (value.length < 2) {
      setResults([]);
      setLoading(false);
      setError(false);
      setSearchedQuery('');
      return undefined;
    }
    let current = true;
    const timer = window.setTimeout(() => {
      setLoading(true);
      setError(false);
      apiGet<{ items: GlobalSearchResult[] }>(`${prefix}/search?q=${encodeURIComponent(value)}`, { auth: true })
        .then((response) => { if (current) { setResults(response.items ?? []); setSearchedQuery(value); } })
        .catch(() => { if (current) { setResults([]); setError(true); } })
        .finally(() => { if (current) setLoading(false); });
    }, 220);
    return () => { current = false; window.clearTimeout(timer); };
  }, [prefix, query]);

  useEffect(() => {
    const closeOnOutside = (event: PointerEvent) => {
      if (!container.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('pointerdown', closeOnOutside);
    return () => document.removeEventListener('pointerdown', closeOnOutside);
  }, []);

  function choose(result: GlobalSearchResult) {
    onSelect(result);
    setQuery('');
    setResults([]);
    setOpen(false);
    setActiveIndex(-1);
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Escape') { setOpen(false); setActiveIndex(-1); return; }
    if (!open || results.length === 0) return;
    if (event.key === 'ArrowDown') { event.preventDefault(); setActiveIndex((index) => (index + 1) % results.length); }
    else if (event.key === 'ArrowUp') { event.preventDefault(); setActiveIndex((index) => (index <= 0 ? results.length - 1 : index - 1)); }
    else if (event.key === 'Enter' && activeIndex >= 0) { event.preventDefault(); choose(results[activeIndex]); }
  }

  const status = loading ? PANEL_TEXT.searchLoading : error ? PANEL_TEXT.searchError : results.length ? `${results.length} resultados` : searchedQuery === query.trim() ? PANEL_TEXT.searchNoResults : PANEL_TEXT.searchLoading;

  return (
    <div className="panel-global-search" ref={container}>
      <label className="sr-only" htmlFor="panel-global-search-input">{PANEL_TEXT.searchLabel}</label>
      <input
        id="panel-global-search-input"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={open && query.trim().length >= 2}
        aria-controls="panel-global-search-results"
        aria-activedescendant={activeIndex >= 0 ? `panel-global-search-option-${activeIndex}` : undefined}
        placeholder={PANEL_TEXT.searchPlaceholder}
        value={query}
        onChange={(event) => { setQuery(event.target.value); setOpen(true); setActiveIndex(-1); }}
        onFocus={() => setOpen(true)}
        onKeyDown={onKeyDown}
      />
      {open && query.trim().length >= 2 && (
        <div id="panel-global-search-results" className="panel-global-search-results" role="listbox" aria-label={PANEL_TEXT.searchLabel}>
          <p role="status">{status}</p>
          {results.map((result, index) => (
            <button
              id={`panel-global-search-option-${index}`}
              key={`${result.kind}-${result.id}`}
              type="button"
              role="option"
              aria-selected={activeIndex === index}
              className={activeIndex === index ? 'is-active' : ''}
              onMouseEnter={() => setActiveIndex(index)}
              onClick={() => choose(result)}
            >
              <strong>{result.label}</strong><span>{result.detail}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
