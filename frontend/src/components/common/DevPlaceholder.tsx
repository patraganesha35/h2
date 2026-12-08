import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Construction, Sparkles, CheckCircle, ArrowRight } from 'lucide-react';

interface DevPlaceholderProps {
  title: string;
  role: string;
  route: string;
  description: string;
  upcomingFeatures: string[];
  architectureNote?: string;
}

export function DevPlaceholder({
  title,
  role,
  route,
  description,
  upcomingFeatures,
  architectureNote,
}: DevPlaceholderProps) {
  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-2 border-b">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
            <Badge variant="outline" className="font-mono text-xs">
              {route}
            </Badge>
          </div>
          <p className="text-sm text-muted-foreground mt-1">{description}</p>
        </div>
        <Badge variant="secondary" className="w-fit text-xs px-3 py-1 gap-1 whitespace-nowrap shrink-0">
          <Construction className="h-3.5 w-3.5 text-amber-500 shrink-0" />
          Phase 1 Foundation Placeholder
        </Badge>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <Card className="border-dashed border-2">
          <CardHeader>
            <div className="flex items-center gap-2 text-primary font-medium text-sm">
              <Sparkles className="h-4 w-4" />
              <span>Planned Features for {role}</span>
            </div>
            <CardTitle className="text-lg">Upcoming Capabilities</CardTitle>
            <CardDescription>
              These modules will be connected in future development phases.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2.5 text-sm">
              {upcomingFeatures.map((feat, idx) => (
                <li key={idx} className="flex items-start gap-2 text-muted-foreground">
                  <ArrowRight className="h-4 w-4 text-primary shrink-0 mt-0.5" />
                  <span>{feat}</span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>

        <Card className="bg-muted/30">
          <CardHeader>
            <div className="flex items-center gap-2 text-emerald-600 font-medium text-sm">
              <CheckCircle className="h-4 w-4" />
              <span>Phase 1 Verification Scope</span>
            </div>
            <CardTitle className="text-lg">Active Foundation</CardTitle>
            <CardDescription>
              Architectural components established in this phase.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex items-center justify-between py-1 border-b text-xs">
              <span className="text-muted-foreground">React + TS + Vite Layout:</span>
              <span className="font-semibold text-emerald-600">Active</span>
            </div>
            <div className="flex items-center justify-between py-1 border-b text-xs">
              <span className="text-muted-foreground">FastAPI Async API Client:</span>
              <span className="font-semibold text-emerald-600">Active</span>
            </div>
            <div className="flex items-center justify-between py-1 border-b text-xs">
              <span className="text-muted-foreground">Role Navigation & Shell:</span>
              <span className="font-semibold text-emerald-600">Verified</span>
            </div>
            <div className="flex items-center justify-between py-1 text-xs">
              <span className="text-muted-foreground">Business Logic Separation:</span>
              <span className="font-semibold text-emerald-600">Isolated</span>
            </div>
            {architectureNote && (
              <p className="mt-3 p-2.5 rounded bg-muted text-xs text-muted-foreground border leading-relaxed">
                <span className="font-semibold text-foreground">Architecture Note: </span>
                {architectureNote}
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
