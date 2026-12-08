import { useRef } from 'react';
import { Input } from '@/components/ui/input';

interface OtpInputProps {
  length?: number;
  value: string;
  onChange: (nextValue: string) => void;
  disabled?: boolean;
  hasError?: boolean;
}

export function OtpInput({
  length = 6,
  value,
  onChange,
  disabled = false,
  hasError = false,
}: OtpInputProps) {
  const inputRefs = useRef<Array<HTMLInputElement | null>>([]);
  const digits = Array.from({ length }, (_, idx) => value[idx] || '');

  const focusIndex = (index: number) => {
    const clamped = Math.max(0, Math.min(length - 1, index));
    inputRefs.current[clamped]?.focus();
  };

  const handleChange = (index: number, raw: string) => {
    const numeric = raw.replace(/\D/g, '');
    if (!numeric) {
      const next = digits.map((d, i) => (i === index ? '' : d)).join('');
      onChange(next);
      return;
    }

    // Handle multi-digit autofill/paste inside a single cell
    if (numeric.length > 1) {
      const merged = digits.slice();
      for (let offset = 0; offset < numeric.length && index + offset < length; offset++) {
        merged[index + offset] = numeric[offset];
      }
      onChange(merged.join(''));
      focusIndex(Math.min(length - 1, index + numeric.length));
      return;
    }

    const next = digits.map((d, i) => (i === index ? numeric : d)).join('');
    onChange(next);
    if (index < length - 1) {
      focusIndex(index + 1);
    }
  };

  const handleKeyDown = (index: number, e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Backspace') {
      if (digits[index]) {
        const next = digits.map((d, i) => (i === index ? '' : d)).join('');
        onChange(next);
      } else if (index > 0) {
        const next = digits.map((d, i) => (i === index - 1 ? '' : d)).join('');
        onChange(next);
        focusIndex(index - 1);
      }
      e.preventDefault();
    } else if (e.key === 'ArrowLeft' && index > 0) {
      focusIndex(index - 1);
    } else if (e.key === 'ArrowRight' && index < length - 1) {
      focusIndex(index + 1);
    }
  };

  const handlePaste = (e: React.ClipboardEvent<HTMLInputElement>) => {
    const pastedDigits = e.clipboardData.getData('text').replace(/\D/g, '').slice(0, length);
    if (!pastedDigits) return;
    e.preventDefault();
    onChange(pastedDigits);
    focusIndex(Math.min(length - 1, pastedDigits.length - 1));
  };

  return (
    <div className="flex items-center justify-center gap-2 sm:gap-3" role="group" aria-label="6-digit verification code">
      {digits.map((digit, index) => (
        <Input
          key={index}
          ref={(el) => {
            inputRefs.current[index] = el;
          }}
          type="text"
          inputMode="numeric"
          pattern="[0-9]*"
          autoComplete={index === 0 ? 'one-time-code' : 'off'}
          maxLength={1}
          disabled={disabled}
          aria-label={`OTP digit ${index + 1}`}
          value={digit}
          onChange={(e) => handleChange(index, e.target.value)}
          onKeyDown={(e) => handleKeyDown(index, e)}
          onPaste={handlePaste}
          className={`h-11 w-10 sm:h-12 sm:w-12 text-center text-lg font-bold font-mono tracking-wider ${
            hasError ? 'border-destructive focus-visible:ring-destructive' : ''
          }`}
        />
      ))}
    </div>
  );
}
