import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { TURN_FLAGS } from '@/lib/api';

export interface TurnFilterValues {
  dateFrom: string;
  dateTo: string;
  flag: string;
  sourceId: string;
  model: string;
}

export const EMPTY_FILTERS: TurnFilterValues = {
  dateFrom: '',
  dateTo: '',
  flag: '',
  sourceId: '',
  model: '',
};

interface Props {
  value: TurnFilterValues;
  onChange: (v: TurnFilterValues) => void;
  onApply: () => void;
  onReset: () => void;
}

export function TurnFilters({ value, onChange, onApply, onReset }: Props) {
  const set = (k: keyof TurnFilterValues) => (e: { target: { value: string } }) =>
    onChange({ ...value, [k]: e.target.value });
  return (
    <form
      className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end"
      onSubmit={(e) => {
        e.preventDefault();
        onApply();
      }}
    >
      <label className="text-sm space-y-1">
        <span className="text-muted-foreground">From</span>
        <Input type="date" value={value.dateFrom} onChange={set('dateFrom')} />
      </label>
      <label className="text-sm space-y-1">
        <span className="text-muted-foreground">To</span>
        <Input type="date" value={value.dateTo} onChange={set('dateTo')} />
      </label>
      <label className="text-sm space-y-1">
        <span className="text-muted-foreground">Flag</span>
        <select
          value={value.flag}
          onChange={set('flag')}
          className="h-10 w-full rounded-md border border-input bg-card px-2 text-sm"
        >
          <option value="">Any</option>
          {TURN_FLAGS.map((f) => (
            <option key={f} value={f}>
              {f.replace(/_/g, ' ')}
            </option>
          ))}
        </select>
      </label>
      <label className="text-sm space-y-1">
        <span className="text-muted-foreground">Source ID</span>
        <Input value={value.sourceId} onChange={set('sourceId')} placeholder="any source" />
      </label>
      <label className="text-sm space-y-1">
        <span className="text-muted-foreground">Model</span>
        <Input value={value.model} onChange={set('model')} placeholder="any model" />
      </label>
      <div className="flex gap-2">
        <Button type="submit">Apply</Button>
        <Button type="button" variant="outline" onClick={onReset}>Reset</Button>
      </div>
    </form>
  );
}
