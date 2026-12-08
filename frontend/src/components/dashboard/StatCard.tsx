import type { LucideIcon } from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';

interface StatCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon: LucideIcon;
  tone?: 'default' | 'primary' | 'success' | 'warning';
}

const TONE_STYLES: Record<NonNullable<StatCardProps['tone']>, string> = {
  default: '',
  primary: 'border-primary/30 bg-primary/5',
  success: 'border-emerald-500/30 bg-emerald-500/5',
  warning: 'border-amber-500/30 bg-amber-500/5',
};

export function StatCard({ title, value, subtitle, icon: Icon, tone = 'default' }: StatCardProps) {
  return (
    <Card className={TONE_STYLES[tone]}>
      <CardHeader className="pb-2 flex flex-row items-center justify-between space-y-0">
        <CardTitle className="text-xs font-medium text-muted-foreground">{title}</CardTitle>
        <Icon className="h-4 w-4 text-primary shrink-0" />
      </CardHeader>
      <CardContent>
        <div className="text-2xl font-extrabold tracking-tight">{value}</div>
        {subtitle && <p className="text-[11px] text-muted-foreground mt-1">{subtitle}</p>}
      </CardContent>
    </Card>
  );
}
