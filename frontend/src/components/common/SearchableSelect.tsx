import { SearchableSelect as SearchableSelectBase, type Option, type SearchableSelectProps } from '@ury/ui';

export type { Option, SearchableSelectProps };

export function SearchableSelect({
  placeholder = 'Pilih...',
  ...props
}: SearchableSelectProps) {
  return <SearchableSelectBase placeholder={placeholder} {...props} />;
}
