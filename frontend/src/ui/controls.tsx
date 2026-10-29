import React, { useEffect, useId, useState } from 'react';
import {
  Button as AriaButton,
  type ButtonProps as AriaButtonProps,
  TextField,
  Input,
  TextArea,
  Label,
  Text,
  FieldError,
  Select,
  ComboBox,
  Group,
  SelectValue,
  Popover,
  ListBox,
  ListBoxItem,
  Checkbox as AriaCheckbox,
  ModalOverlay,
  Modal,
  Dialog,
  Heading,
} from 'react-aria-components';
import {
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronDown,
  Info,
  TriangleAlert,
  X,
} from 'lucide-react';
import styles from './controls.module.css';

export type FeedbackTone = 'info' | 'success' | 'warning' | 'error';

interface ButtonProps extends Omit<AriaButtonProps, 'className' | 'children'> {
  children: React.ReactNode;
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  size?: 'small' | 'normal';
  iconOnly?: boolean;
  pending?: boolean;
  className?: string;
}
export function Button({
  children,
  variant = 'secondary',
  size = 'normal',
  iconOnly,
  pending,
  className = '',
  isDisabled,
  ...props
}: ButtonProps) {
  return (
    <AriaButton
      {...props}
      isDisabled={isDisabled || pending}
      aria-busy={pending || undefined}
      className={[
        styles.button,
        styles[variant],
        size === 'small' && styles.small,
        iconOnly && styles.icon,
        className,
      ]
        .filter(Boolean)
        .join(' ')}
    >
      {children}
    </AriaButton>
  );
}

interface FieldProps extends Omit<React.InputHTMLAttributes<HTMLInputElement>, 'size' | 'type'> {
  label: string;
  help?: string;
  error?: string;
  type?:
    | 'text'
    | 'search'
    | 'email'
    | 'password'
    | 'url'
    | 'tel'
    | 'number'
    | 'date'
    | 'time'
    | 'datetime-local';
}
/** File inputs stay native and uncontrolled; text-field state must never write their value. */
export function FileField({
  label,
  help,
  ...props
}: Omit<React.InputHTMLAttributes<HTMLInputElement>, 'type' | 'value' | 'defaultValue' | 'size'> & {
  label: string;
  help?: string;
}) {
  const generatedId = useId();
  const id = props.id || generatedId;
  return (
    <div className={styles.field}>
      <label className={styles.label} htmlFor={id}>
        {label}
      </label>
      <input
        {...props}
        id={id}
        type="file"
        className={styles.input}
        aria-describedby={help ? `${id}-help` : undefined}
      />
      {help && (
        <span id={`${id}-help`} className={styles.help}>
          {help}
        </span>
      )}
    </div>
  );
}
export function Field({ label, help, error, ...props }: FieldProps) {
  return (
    <TextField
      className={styles.field}
      isInvalid={Boolean(error)}
      isDisabled={props.disabled}
      validationBehavior="aria"
    >
      <Label className={styles.label}>{label}</Label>
      <Input {...props} className={styles.input} aria-invalid={Boolean(error) || undefined} />
      {help && (
        <Text slot="description" className={styles.help}>
          {help}
        </Text>
      )}
      {error && <FieldError className={styles.error}>{error}</FieldError>}
    </TextField>
  );
}
export function TextareaField({
  label,
  help,
  ...props
}: React.TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string; help?: string }) {
  return (
    <TextField className={styles.field} isDisabled={props.disabled}>
      <Label className={styles.label}>{label}</Label>
      <TextArea {...props} className={`${styles.input} ${styles.textarea}`} />
      {help && (
        <Text slot="description" className={styles.help}>
          {help}
        </Text>
      )}
    </TextField>
  );
}
export interface SelectOption {
  disabled?: boolean;
  id: string;
  label: string;
}
export function MultiSelectField({
  label,
  selected,
  onChange,
  options,
}: {
  label: string;
  selected: string[];
  onChange: (selected: string[]) => void;
  options: SelectOption[];
}) {
  const [search, setSearch] = useState('');
  const visible = options.filter(option =>
    option.label.toLocaleLowerCase().includes(search.toLocaleLowerCase())
  );
  return (
    <details className={styles.multiSelect}>
      <summary>
        {label} <span className={styles.help}>{selected.length} selected</span>
      </summary>
      <div className={styles.multiSelectBody}>
        {options.length > 8 && (
          <Field
            label={`Search ${label.toLowerCase()}`}
            type="search"
            value={search}
            onChange={event => setSearch(event.target.value)}
          />
        )}
        <div className={styles.multiSelectActions}>
          <Button size="small" onPress={() => onChange(options.map(option => option.id))}>
            Select all
          </Button>
          <Button size="small" onPress={() => onChange([])}>
            Clear
          </Button>
        </div>
        <fieldset className={styles.multiSelectOptions}>
          <legend className={styles.help}>{label} options</legend>
          {visible.map(option => (
            <Checkbox
              key={option.id}
              selected={selected.includes(option.id)}
              onChange={checked =>
                onChange(
                  checked ? [...selected, option.id] : selected.filter(id => id !== option.id)
                )
              }
            >
              {option.label}
            </Checkbox>
          ))}
          {!visible.length && <p className={styles.help}>No matching options.</p>}
        </fieldset>
      </div>
    </details>
  );
}
export function ComboBoxField({
  label,
  value,
  onChange,
  options,
  disabled,
}: {
  label: string;
  value: string | null;
  onChange: (value: string | null) => void;
  options: SelectOption[];
  disabled?: boolean;
}) {
  return (
    <ComboBox<SelectOption>
      className={styles.field}
      defaultItems={options}
      selectedKey={value}
      isDisabled={disabled}
      onSelectionChange={key => onChange(key == null ? null : String(key))}
      defaultFilter={(text, search) =>
        text.toLocaleLowerCase().includes(search.toLocaleLowerCase())
      }
    >
      <Label className={styles.label}>{label}</Label>
      <Group className={styles.comboGroup}>
        <Input className={styles.input} placeholder="Type to search…" />
        <AriaButton
          className={styles.comboToggle}
          aria-label={`Show ${label.toLowerCase()} options`}
        >
          <ChevronDown aria-hidden="true" />
        </AriaButton>
      </Group>
      <Popover className={styles.popover}>
        <ListBox<SelectOption>
          className={styles.listBox}
          renderEmptyState={() => 'No matching options.'}
        >
          {option => (
            <ListBoxItem
              className={styles.option}
              id={option.id}
              textValue={option.label}
              isDisabled={option.disabled}
            >
              {option.label}
            </ListBoxItem>
          )}
        </ListBox>
      </Popover>
    </ComboBox>
  );
}
export function SelectField({
  label,
  value,
  onChange,
  options,
  placeholder = 'Select…',
  disabled,
  help,
}: {
  label: string;
  value: string | null;
  onChange: (value: string) => void;
  options: SelectOption[];
  placeholder?: string;
  disabled?: boolean;
  help?: string;
}) {
  return (
    <Select
      className={styles.field}
      selectedKey={value || null}
      onSelectionChange={key => onChange(String(key))}
      isDisabled={disabled}
      placeholder={placeholder}
    >
      <Label className={styles.label}>{label}</Label>
      <AriaButton className={styles.selectTrigger}>
        <SelectValue />
        <ChevronDown aria-hidden="true" />
      </AriaButton>
      <Popover className={styles.popover}>
        <ListBox className={styles.listBox} items={options}>
          {option => (
            <ListBoxItem
              className={styles.option}
              id={option.id}
              textValue={option.label}
              isDisabled={option.disabled}
            >
              {option.label}
            </ListBoxItem>
          )}
        </ListBox>
      </Popover>
      {help && (
        <Text slot="description" className={styles.help}>
          {help}
        </Text>
      )}
    </Select>
  );
}
export function Checkbox({
  children,
  selected,
  onChange,
  disabled,
}: {
  children: React.ReactNode;
  selected: boolean;
  onChange: (selected: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <AriaCheckbox
      className={styles.checkbox}
      isSelected={selected}
      onChange={onChange}
      isDisabled={disabled}
    >
      <span className={styles.check}>
        <Check aria-hidden="true" />
      </span>
      {children}
    </AriaCheckbox>
  );
}

export function ModalDialog({
  open,
  onClose,
  title,
  children,
  actions,
  wide,
  pending,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
  actions?: React.ReactNode;
  wide?: boolean;
  pending?: boolean;
}) {
  return (
    <ModalOverlay
      isOpen={open}
      onOpenChange={next => {
        if (!next && !pending) onClose();
      }}
      isDismissable={!pending}
      isKeyboardDismissDisabled={pending}
      className={styles.overlay}
    >
      <Modal className={`${styles.modal} ${wide ? styles.wide : ''}`}>
        <Dialog className={styles.dialog}>
          <div className={styles.dialogHeader}>
            <Heading slot="title">{title}</Heading>
            <Button
              variant="ghost"
              iconOnly
              aria-label={`Close ${title}`}
              onPress={onClose}
              isDisabled={pending}
            >
              <X aria-hidden="true" />
            </Button>
          </div>
          <div className={styles.dialogBody}>{children}</div>
          {actions && <div className={styles.dialogFooter}>{actions}</div>}
        </Dialog>
      </Modal>
    </ModalOverlay>
  );
}

const toneIcons = { info: Info, success: CheckCircle2, warning: TriangleAlert, error: AlertCircle };
export function Notice({
  children,
  tone = 'info',
  live = false,
}: {
  children: React.ReactNode;
  tone?: FeedbackTone;
  live?: boolean;
}) {
  const Icon = toneIcons[tone];
  return (
    <div
      className={styles.notice}
      data-tone={tone}
      role={tone === 'error' ? 'alert' : live ? 'status' : undefined}
    >
      <Icon aria-hidden="true" />
      <div>{children}</div>
    </div>
  );
}
export function Badge({ children, tone }: { children: React.ReactNode; tone?: FeedbackTone }) {
  return (
    <span className={styles.badge} data-tone={tone}>
      {children}
    </span>
  );
}
export function Toast({
  message,
  tone = 'info',
  onClose,
}: {
  message: string;
  tone?: FeedbackTone;
  onClose: () => void;
}) {
  useEffect(() => {
    if (tone === 'error' || tone === 'warning') return;
    const timer = window.setTimeout(onClose, 8000);
    return () => window.clearTimeout(timer);
  }, [message, tone, onClose]);
  return (
    <div className={styles.toast}>
      <Notice tone={tone} live>
        <div className={styles.toastMessage}>{message}</div>
        <Button variant="ghost" size="small" onPress={onClose} aria-label="Dismiss notification">
          <X aria-hidden="true" />
        </Button>
      </Notice>
    </div>
  );
}
