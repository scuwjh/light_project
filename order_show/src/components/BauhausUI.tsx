import React, { useEffect, useRef, useState } from 'react';
import { Check, ChevronDown } from 'lucide-react';

const COLORS = {
  primary: 'bg-blue-500 hover:bg-blue-600 text-white dark:bg-blue-600 dark:hover:bg-blue-500',
  secondary: 'bg-emerald-500 hover:bg-emerald-600 text-white dark:bg-emerald-600 dark:hover:bg-emerald-500',
  accent: 'bg-amber-500 hover:bg-amber-600 text-white dark:bg-amber-500 dark:hover:bg-amber-400',
  muted: 'bg-gray-100 hover:bg-gray-200 text-gray-900 dark:bg-slate-800 dark:hover:bg-slate-700 dark:text-slate-100',
};

const RADIUS = 'rounded-lg';
const TRANSITION = 'transition-all duration-200 ease-out';

type SelectOption = string | { label: string; value: string };

const normalizeOption = (option: SelectOption): { label: string; value: string } =>
  typeof option === 'string' ? { label: option, value: option } : option;

export const FlatCard: React.FC<{
  children: React.ReactNode;
  className?: string;
  title?: string;
  accentColor?: string;
}> = ({ children, className = '', title, accentColor = 'bg-white' }) => {
  return (
    <div className={`relative bg-white dark:bg-slate-900 border border-gray-100/70 dark:border-slate-800 ${accentColor} ${RADIUS} ${className}`}>
      {title && (
        <div className="px-6 py-4 border-b border-gray-100/60 dark:border-slate-800">
          <h3 className="font-bold text-gray-900 text-lg tracking-tight dark:text-slate-100">{title}</h3>
        </div>
      )}
      <div className="p-6">{children}</div>
    </div>
  );
};

export const FlatInput: React.FC<React.InputHTMLAttributes<HTMLInputElement> & { label?: string }> = ({
  label,
  className,
  ...props
}) => {
  return (
    <div className="flex flex-col gap-2 w-full group">
      {label ? (
        <label className="text-sm font-semibold text-gray-500 uppercase tracking-wide group-focus-within:text-blue-500 transition-colors dark:text-slate-400 dark:group-focus-within:text-blue-300">
          {label}
        </label>
      ) : null}
      <input
        className={`w-full p-2 bg-gray-100 text-gray-900 ${RADIUS} outline-none border-2 border-transparent focus:bg-white focus:border-blue-500 placeholder:text-gray-400 font-medium ${TRANSITION} ${className}
        dark:bg-slate-900 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-blue-400`}
        {...props}
      />
    </div>
  );
};

interface FlatSelectProps {
  label?: string;
  options: SelectOption[];
  value?: string;
  onChange?: (value: string, option: { label: string; value: string }) => void;
  className?: string;
  placeholder?: string;
  disabled?: boolean;
}

export const FlatSelect: React.FC<FlatSelectProps> = ({
  label,
  options = [],
  value,
  onChange,
  className = '',
  placeholder = 'Select...',
  disabled = false,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [internalValue, setInternalValue] = useState<string>(() => {
    if (value !== undefined) return value;
    if (options.length === 0) return '';
    return normalizeOption(options[0]).value;
  });
  const wrapperRef = useRef<HTMLDivElement>(null);

  const normalizedOptions = options.map(normalizeOption);
  const currentValue = value !== undefined ? value : internalValue;
  const currentOption = normalizedOptions.find((opt) => opt.value === currentValue);

  const handleSelect = (option: { label: string; value: string }) => {
    if (value === undefined) {
      setInternalValue(option.value);
    }
    onChange?.(option.value, option);
    setIsOpen(false);
  };

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (wrapperRef.current && !wrapperRef.current.contains(event.target as Node)) {
        setIsOpen(false);
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  useEffect(() => {
    if (disabled && isOpen) {
      setIsOpen(false);
    }
  }, [disabled, isOpen]);

  return (
    <div className={`flex flex-col gap-2 w-full group ${className}`} ref={wrapperRef}>
      {label ? (
        <label className="text-sm font-semibold text-gray-500 uppercase tracking-wide group-focus-within:text-blue-500 transition-colors dark:text-slate-400 dark:group-focus-within:text-blue-300">
          {label}
        </label>
      ) : null}
      <div className="relative">
        <button
          type="button"
          onClick={() => {
            if (!disabled) {
              setIsOpen(!isOpen);
            }
          }}
          disabled={disabled}
          className={`w-full p-2 text-left font-medium ${RADIUS} flex justify-between items-center outline-none border-2 ${TRANSITION}
            ${isOpen ? 'bg-white border-blue-500 dark:bg-slate-800 dark:border-blue-400' : 'bg-gray-100 border-transparent hover:bg-gray-200 text-gray-900 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800'}
            ${disabled ? 'opacity-60 cursor-not-allowed hover:bg-gray-100 dark:hover:bg-slate-900' : ''}
          `}
        >
          <span className="truncate mr-2">{currentOption?.label || placeholder}</span>
          <ChevronDown className={`w-5 h-5 text-gray-500 transition-transform duration-300 ${isOpen ? 'rotate-180 text-blue-500' : 'dark:text-slate-500'}`} />
        </button>

        {isOpen && (
          <div className={`absolute z-50 top-[calc(100%+8px)] left-0 w-full max-h-64 overflow-y-auto bg-white border-2 border-gray-100 ${RADIUS} p-2 shadow-sm dark:bg-slate-900 dark:border-slate-800`}>
            {normalizedOptions.map((option) => (
              <button
                key={option.value}
                type="button"
                onClick={() => handleSelect(option)}
                className={`w-full text-left px-3 py-2 text-sm font-medium rounded-md flex items-center justify-between group ${TRANSITION}
                  ${option.value === currentValue ? 'bg-blue-50 text-blue-700 dark:bg-blue-900/40 dark:text-blue-100' : 'hover:bg-gray-50 text-gray-700 dark:hover:bg-slate-800 dark:text-slate-200'}
                `}
              >
                <span className="truncate">{option.label}</span>
                {option.value === currentValue ? <Check className="w-4 h-4 text-blue-500 dark:text-blue-300" /> : null}
              </button>
            ))}
            {normalizedOptions.length === 0 && (
              <div className="p-4 text-gray-400 text-sm font-medium text-center dark:text-slate-500">No options</div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};

export const FlatButton: React.FC<{
  children: React.ReactNode;
  variant?: 'primary' | 'secondary' | 'outline' | 'ghost';
  icon?: React.ReactNode;
  className?: string;
  onClick?: () => void;
  disabled?: boolean;
}> = ({ children, variant = 'primary', icon, className = '', onClick, disabled }) => {
  let styles = `flex items-center justify-center gap-2 px-6 py-3.5 font-bold text-sm tracking-wide ${RADIUS} ${TRANSITION} active:scale-95 disabled:opacity-70 disabled:cursor-not-allowed dark:text-slate-100`;

  if (variant === 'primary') {
    styles += ` ${COLORS.primary} hover:scale-105`;
  } else if (variant === 'secondary') {
    styles += ` ${COLORS.secondary} hover:scale-105`;
  } else if (variant === 'outline') {
    styles += ` border-2 border-blue-500 text-blue-600 hover:bg-blue-500 hover:text-white hover:scale-105 dark:border-blue-400 dark:text-blue-100`;
  } else if (variant === 'ghost') {
    styles += ` ${COLORS.muted} hover:scale-105`;
  }

  return (
    <button onClick={onClick} disabled={disabled} className={`${styles} ${className}`}>
      {icon}
      {children}
    </button>
  );
};

interface FlatAccordionProps {
  title: React.ReactNode;
  children: React.ReactNode;
  defaultOpen?: boolean;
  open?: boolean;
  onToggle?: (nextOpen: boolean) => void;
  actions?: React.ReactNode;
}

export const FlatAccordion: React.FC<FlatAccordionProps> = ({
  title,
  children,
  defaultOpen = false,
  open,
  onToggle,
  actions,
}) => {
  const isControlled = open !== undefined;
  const [internalOpen, setInternalOpen] = useState(defaultOpen);
  const isOpen = isControlled ? open : internalOpen;

  const handleToggle = () => {
    const next = !isOpen;
    if (!isControlled) {
      setInternalOpen(next);
    }
    onToggle?.(next);
  };

  return (
    <div className={`bg-white ${RADIUS} overflow-hidden border border-gray-100 dark:bg-slate-900 dark:border-slate-800`}>
      <div className="flex items-center gap-3 p-4 hover:bg-gray-50 transition-colors text-left group dark:hover:bg-slate-800">
        <button
          type="button"
          onClick={handleToggle}
          className="flex-1 text-left"
        >
          <span className="font-bold text-gray-900 text-sm uppercase tracking-wide group-hover:text-blue-600 transition-colors dark:text-slate-100">
            {title}
          </span>
        </button>
        <div className="flex items-center gap-2 shrink-0">
          {actions}
          <button
            type="button"
            onClick={handleToggle}
            className="p-1 rounded hover:bg-gray-100 transition-colors dark:hover:bg-slate-700"
            aria-label={isOpen ? '收起' : '展开'}
          >
            <ChevronDown className={`w-5 h-5 text-gray-400 transition-transform duration-300 ${isOpen ? 'rotate-180 text-blue-500' : 'dark:text-slate-500'}`} />
          </button>
        </div>
      </div>
      {isOpen ? (
        <div className="p-6 border-t border-gray-100 bg-gray-50/70 text-sm text-gray-700 leading-relaxed dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200">{children}</div>
      ) : null}
    </div>
  );
};

export const BackgroundDecorations = () => (
  <div className="fixed inset-0 pointer-events-none overflow-hidden z-0">
    <div className="absolute -top-20 -right-20 w-[520px] h-[520px] bg-blue-500/10 rounded-full blur-3xl dark:bg-blue-400/10" />
    <div className="absolute -bottom-36 -left-24 w-[420px] h-[420px] bg-amber-500/10 rotate-45 rounded-[60px] blur-2xl dark:bg-amber-300/10" />
    <div className="absolute top-1/3 -left-16 w-[320px] h-[320px] bg-emerald-500/10 rounded-full blur-3xl dark:bg-emerald-400/10" />
  </div>
);
