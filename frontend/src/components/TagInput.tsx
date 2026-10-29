import { useState } from 'react';
import { X } from 'lucide-react';
import type { TagInputProps } from '../interfaces/ui';
import { Button, Field, Badge } from '../ui/controls';
import { workspaceStyles as s } from '../ui/workspace';
export default function TagInput({
  value = [],
  onChange,
  placeholder = 'Add a value',
  disabled = false,
}: TagInputProps) {
  const [draft, setDraft] = useState('');
  const add = () => {
    const next = draft
      .split(/[,;]+/)
      .map(item => item.trim())
      .filter(Boolean);
    onChange([...new Set([...value, ...next])]);
    setDraft('');
  };
  return (
    <div className={s.stack}>
      <div className={s.actions}>
        {value.map(item => (
          <Badge key={item}>
            {item}
            <Button
              size="small"
              variant="ghost"
              aria-label={`Remove ${item}`}
              isDisabled={disabled}
              onPress={() => onChange(value.filter(candidate => candidate !== item))}
            >
              <X aria-hidden="true" />
            </Button>
          </Badge>
        ))}
      </div>
      <div className={s.row}>
        <Field
          label={placeholder}
          disabled={disabled}
          value={draft}
          onChange={event => setDraft(event.target.value)}
          onKeyDown={event => {
            if (event.key === 'Enter' || event.key === ',') {
              event.preventDefault();
              add();
            }
          }}
        />
        <Button onPress={add} isDisabled={disabled || !draft.trim()}>
          Add
        </Button>
      </div>
    </div>
  );
}
