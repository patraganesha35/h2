import { Link } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import {
  ShieldCheck,
  Building2,
  GraduationCap,
  Sparkles,
  ArrowRight,
  CheckCircle2,
  QrCode,
  Wallet,
  CalendarDays,
  UtensilsCrossed,
} from 'lucide-react';

export function LandingPage() {
  return (
    <div className="pb-16">
      {/* Hero Section */}
      <section className="relative overflow-hidden border-b bg-gradient-to-b from-orange-50/70 via-background to-background dark:from-orange-950/20">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-24 left-1/2 -translate-x-1/2 h-72 w-[42rem] rounded-full bg-primary/10 blur-3xl"
        />

        <div className="container relative mx-auto px-4 sm:px-6 pt-14 pb-16 text-center max-w-4xl space-y-7">
          <Badge
            variant="outline"
            className="mx-auto px-3.5 py-1.5 text-xs font-medium gap-1.5 border-primary/25 bg-background/80 text-primary shadow-sm"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Smart Campus Dining &amp; Meal Subscriptions
          </Badge>

          <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight text-foreground leading-[1.1]">
            Delicious Meals,{' '}
            <span className="text-primary">Right on Schedule</span>
          </h1>

          <p className="text-base sm:text-xl text-muted-foreground max-w-2xl mx-auto leading-relaxed">
            Subscribe once to trusted partner messes and dining halls around your campus.
            Browse daily menus, manage meal credits, and check in with a quick QR scan.
          </p>

          {/* Call to Actions */}
          <div className="flex flex-wrap items-center justify-center gap-3.5 pt-1">
            <Link to="/register">
              <Button size="lg" className="gap-2 shadow-md px-6">
                Create Free Account
                <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
            <Link to="/discover">
              <Button size="lg" variant="outline" className="gap-2 bg-background/80 px-6">
                <UtensilsCrossed className="h-4 w-4 text-primary" />
                Browse Partner Hotels
              </Button>
            </Link>
          </div>

          {/* Key Benefits Strip */}
          <div className="grid gap-4 sm:grid-cols-3 pt-6 text-left">
            <div className="rounded-xl border bg-card/90 p-4 shadow-sm transition-shadow hover:shadow-md">
              <div className="flex items-center gap-2.5 font-semibold text-sm text-foreground mb-1.5">
                <div className="h-8 w-8 rounded-lg bg-primary/10 flex items-center justify-center text-primary shrink-0">
                  <CalendarDays className="h-4 w-4" />
                </div>
                Flexible Meal Plans
              </div>
              <p className="text-xs text-muted-foreground leading-relaxed">
                Choose weekly, monthly, or credit-based plans with transparent daily &amp; weekly menus.
              </p>
            </div>

            <div className="rounded-xl border bg-card/90 p-4 shadow-sm transition-shadow hover:shadow-md">
              <div className="flex items-center gap-2.5 font-semibold text-sm text-foreground mb-1.5">
                <div className="h-8 w-8 rounded-lg bg-primary/10 flex items-center justify-center text-primary shrink-0">
                  <QrCode className="h-4 w-4" />
                </div>
                Instant QR Check-In
              </div>
              <p className="text-xs text-muted-foreground leading-relaxed">
                Skip the queue—scan your hotel&apos;s counter QR code right from your smartphone.
              </p>
            </div>

            <div className="rounded-xl border bg-card/90 p-4 shadow-sm transition-shadow hover:shadow-md">
              <div className="flex items-center gap-2.5 font-semibold text-sm text-foreground mb-1.5">
                <div className="h-8 w-8 rounded-lg bg-primary/10 flex items-center justify-center text-primary shrink-0">
                  <Wallet className="h-4 w-4" />
                </div>
                Smart Credit Wallet
              </div>
              <p className="text-xs text-muted-foreground leading-relaxed">
                Cancel upcoming meals before cutoff deadlines and automatically restore credits.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Role Dashboards Quick Access Section */}
      <section className="container mx-auto px-4 sm:px-6 max-w-5xl pt-16">
        <div className="text-center space-y-2 mb-10">
          <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
            Built for Everyone on Campus
          </h2>
          <p className="text-sm sm:text-base text-muted-foreground max-w-xl mx-auto">
            Dedicated portals for students, partner dining halls, and platform administrators.
          </p>
        </div>

        <div className="grid gap-6 md:grid-cols-3">
          {/* Student Card */}
          <Card className="group hover:border-primary/50 hover:shadow-md transition-all flex flex-col justify-between">
            <CardHeader className="space-y-3">
              <div className="h-11 w-11 rounded-xl bg-primary/10 flex items-center justify-center text-primary group-hover:bg-primary group-hover:text-primary-foreground transition-colors">
                <GraduationCap className="h-5 w-5" />
              </div>
              <div className="space-y-1.5">
                <CardTitle className="text-lg">Student Portal</CardTitle>
                <CardDescription className="leading-relaxed">
                  Browse meal plans, preview weekly menus, and check in effortlessly at partner hotels.
                </CardDescription>
              </div>
              <ul className="space-y-1.5 pt-1 text-xs text-muted-foreground">
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                  Daily menus &amp; meal customizations
                </li>
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                  Live credit wallet &amp; easy cancellations
                </li>
              </ul>
            </CardHeader>
            <CardContent className="pt-0">
              <Link to="/student">
                <Button variant="outline" className="w-full gap-1.5 group-hover:border-primary/40">
                  Launch Student View
                  <ArrowRight className="h-3.5 w-3.5 shrink-0" />
                </Button>
              </Link>
            </CardContent>
          </Card>

          {/* Hotel Owner Card */}
          <Card className="group hover:border-primary/50 hover:shadow-md transition-all flex flex-col justify-between">
            <CardHeader className="space-y-3">
              <div className="h-11 w-11 rounded-xl bg-primary/10 flex items-center justify-center text-primary group-hover:bg-primary group-hover:text-primary-foreground transition-colors">
                <Building2 className="h-5 w-5" />
              </div>
              <div className="space-y-1.5">
                <CardTitle className="text-lg">Hotel Owner Portal</CardTitle>
                <CardDescription className="leading-relaxed">
                  Publish menus, print your permanent counter QR code, and track daily meal demand.
                </CardDescription>
              </div>
              <ul className="space-y-1.5 pt-1 text-xs text-muted-foreground">
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                  Real-time attendance &amp; prep counts
                </li>
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                  Staff roles, plans &amp; revenue reports
                </li>
              </ul>
            </CardHeader>
            <CardContent className="pt-0">
              <Link to="/hotel">
                <Button variant="outline" className="w-full gap-1.5 group-hover:border-primary/40">
                  Launch Hotel View
                  <ArrowRight className="h-3.5 w-3.5 shrink-0" />
                </Button>
              </Link>
            </CardContent>
          </Card>

          {/* Super Admin Card */}
          <Card className="group hover:border-primary/50 hover:shadow-md transition-all flex flex-col justify-between">
            <CardHeader className="space-y-3">
              <div className="h-11 w-11 rounded-xl bg-primary/10 flex items-center justify-center text-primary group-hover:bg-primary group-hover:text-primary-foreground transition-colors">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <div className="space-y-1.5">
                <CardTitle className="text-lg">Super Admin Console</CardTitle>
                <CardDescription className="leading-relaxed">
                  Oversee partner hotel onboarding, platform plans, compliance audits, and growth metrics.
                </CardDescription>
              </div>
              <ul className="space-y-1.5 pt-1 text-xs text-muted-foreground">
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                  Hotel approval &amp; tenant governance
                </li>
                <li className="flex items-center gap-2">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                  Platform analytics &amp; audit logs
                </li>
              </ul>
            </CardHeader>
            <CardContent className="pt-0">
              <Link to="/admin">
                <Button variant="outline" className="w-full gap-1.5 group-hover:border-primary/40">
                  Launch Admin View
                  <ArrowRight className="h-3.5 w-3.5 shrink-0" />
                </Button>
              </Link>
            </CardContent>
          </Card>
        </div>
      </section>

      {/* How it Works Section */}
      <section id="how-it-works" className="container mx-auto px-4 sm:px-6 max-w-5xl pt-16">
        <div className="rounded-2xl border bg-muted/30 p-6 sm:p-10 space-y-8">
          <div className="text-center sm:text-left flex flex-col sm:flex-row sm:items-end justify-between gap-4">
            <div className="space-y-1.5">
              <span className="text-xs font-semibold uppercase tracking-wider text-primary">
                How It Works
              </span>
              <h3 className="text-2xl font-bold tracking-tight text-foreground">
                From Subscription to Plate in Three Simple Steps
              </h3>
              <p className="text-sm text-muted-foreground">
                Designed for fast campus dining halls with zero extra counter hardware.
              </p>
            </div>
            <Link to="/hotels/onboard" className="shrink-0">
              <Button variant="ghost" size="sm" className="gap-1.5 text-primary hover:text-primary">
                Register a Partner Hotel
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </Link>
          </div>

          <div className="grid gap-5 sm:grid-cols-3">
            <div className="p-5 rounded-xl bg-card border shadow-sm space-y-2.5">
              <div className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-primary/10 text-primary font-bold text-sm">
                1
              </div>
              <div className="font-semibold text-base text-foreground">
                Hotel Displays Counter QR
              </div>
              <p className="text-xs text-muted-foreground leading-relaxed">
                Partner hotels display their permanent MealPass QR code right at the dining counter or entrance.
              </p>
            </div>

            <div className="p-5 rounded-xl bg-card border shadow-sm space-y-2.5">
              <div className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-primary/10 text-primary font-bold text-sm">
                2
              </div>
              <div className="font-semibold text-base text-foreground">
                Student Scans on Arrival
              </div>
              <p className="text-xs text-muted-foreground leading-relaxed">
                Subscribed students scan the QR code using their smartphone inside the MealPass app.
              </p>
            </div>

            <div className="p-5 rounded-xl bg-card border shadow-sm space-y-2.5">
              <div className="inline-flex h-8 w-8 items-center justify-center rounded-full bg-primary/10 text-primary font-bold text-sm">
                3
              </div>
              <div className="font-semibold text-base text-foreground">
                Instant Meal Verification
              </div>
              <p className="text-xs text-muted-foreground leading-relaxed">
                Active passes are verified in real time, credits update automatically, and attendance is logged.
              </p>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
