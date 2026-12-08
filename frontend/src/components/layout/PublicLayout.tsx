import { Outlet, Link } from 'react-router-dom';
import { UtensilsCrossed, ArrowRight, LayoutDashboard, LogOut } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { useAuth } from '@/context/AuthContext';

export function PublicLayout() {
  const { isAuthenticated, logout, getDefaultDashboardPath } = useAuth();

  return (
    <div className="min-h-screen flex flex-col bg-background">
      {/* Main Navigation Header */}
      <header className="sticky top-0 z-40 w-full border-b bg-background/95 backdrop-blur-md">
        <div className="container mx-auto flex h-16 items-center justify-between px-4 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5 font-bold text-xl tracking-tight text-foreground">
            <div className="h-9 w-9 rounded-lg bg-primary flex items-center justify-center text-primary-foreground shadow-sm">
              <UtensilsCrossed className="h-5 w-5" />
            </div>
            <span>Meal<span className="text-primary">Pass</span></span>
          </Link>

          <nav className="hidden lg:flex items-center gap-6 text-sm font-medium text-muted-foreground">
            <Link to="/" className="hover:text-foreground transition-colors">Home</Link>
            <Link to="/discover" className="hover:text-foreground transition-colors">Discover Hotels</Link>
            <a href="/#how-it-works" className="hover:text-foreground transition-colors">How It Works</a>
          </nav>

          <div className="flex items-center gap-2 sm:gap-3">
            {isAuthenticated ? (
              <>
                <Link to={getDefaultDashboardPath()}>
                  <Button variant="outline" size="sm" className="gap-1.5">
                    <LayoutDashboard className="h-3.5 w-3.5" />
                    Workspace
                  </Button>
                </Link>
                <Button variant="ghost" size="sm" onClick={() => void logout()} className="gap-1.5">
                  <LogOut className="h-3.5 w-3.5" />
                  Sign Out
                </Button>
              </>
            ) : (
              <>
                <Link to="/login">
                  <Button variant="ghost" size="sm">Sign In</Button>
                </Link>
                <Link to="/register">
                  <Button size="sm" className="gap-1.5 shadow-sm">
                    Get Started
                    <ArrowRight className="h-3.5 w-3.5 shrink-0" />
                  </Button>
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Main Content Area */}
      <main className="flex-1">
        <Outlet />
      </main>

      {/* Footer */}
      <footer className="border-t bg-muted/30 py-8 text-xs text-muted-foreground">
        <div className="container mx-auto px-4 sm:px-6 flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <div className="h-6 w-6 rounded-md bg-primary/10 flex items-center justify-center text-primary">
              <UtensilsCrossed className="h-3.5 w-3.5" />
            </div>
            <span className="font-semibold text-foreground">MealPass</span>
            <span>— Smart Campus Meal Subscriptions</span>
          </div>
          <div className="flex items-center gap-5">
            <Link to="/" className="hover:text-foreground transition-colors">Home</Link>
            <Link to="/hotels/onboard" className="hover:text-foreground transition-colors">Partner With Us</Link>
            <Link to="/login" className="hover:text-foreground transition-colors">Sign In</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
