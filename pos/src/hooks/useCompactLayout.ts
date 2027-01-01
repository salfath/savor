import { useEffect, useState } from 'react';

export function useCompactLayout(maxWidth = 1023) {
  const query = `(max-width: ${maxWidth}px)`;
  const [compact, setCompact] = useState(() =>
    typeof window !== 'undefined' ? window.matchMedia(query).matches : false
  );

  useEffect(() => {
    const media = window.matchMedia(query);
    const update = () => setCompact(media.matches);
    update();
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, [query]);

  return compact;
}
