import { useState } from "react";
import ThemeToggle from "@/components/ThemeToggle";
import { NavLink, Navigate, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  Archive,
  Calculator,
  Car,
  FileSpreadsheet,
  HandCoins,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  PackagePlus,
  ReceiptText,
  ShoppingCart,
  Truck,
  Users,
  Wallet,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Sheet, SheetClose, SheetContent, SheetTitle } from "@/components/ui/sheet";
import { LoadingBlock } from "@/components/StateBlock";
import { endSession } from "@/lib/session";
import { useMe } from "@/lib/useMe";
import type { User } from "@/lib/types";
import { cn } from "@/lib/utils";

const NAV_GROUPS = [
  {
    label: "Operasional",
    items: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard, testid: "nav-dashboard" },
      { to: "/pos", label: "Kasir POS", icon: ShoppingCart, testid: "nav-pos" },
      { to: "/transaksi", label: "Transaksi", icon: ReceiptText, testid: "nav-transactions" },
      { to: "/kendaraan", label: "Riwayat Kendaraan", icon: Car, testid: "nav-vehicles" },
      { to: "/piutang-hutang", label: "Piutang & Hutang", icon: HandCoins, testid: "nav-debts" },
      { to: "/pengeluaran", label: "Pengeluaran", icon: Wallet, testid: "nav-expenses" },
    ],
  },
  {
    label: "Data bengkel",
    items: [
      { to: "/produk", label: "Produk", icon: Package, testid: "nav-products" },
      { to: "/stok-masuk", label: "Stok Masuk", icon: PackagePlus, testid: "nav-stock-in" },
      { to: "/pelanggan", label: "Pelanggan", icon: Users, testid: "nav-customers" },
      { to: "/distributor", label: "Distributor", icon: Truck, testid: "nav-suppliers" },
    ],
  },
  {
    label: "Laporan & referensi",
    items: [
      { to: "/laporan", label: "Laporan Bulanan Excel", icon: FileSpreadsheet, testid: "nav-reports" },
      { to: "/laporan-kas", label: "Laporan Kas & Pajak", icon: Calculator, testid: "nav-books" },
      { to: "/laporan-excel", label: "Laporan Excel", icon: FileSpreadsheet, testid: "nav-excel-reports" },
      { to: "/impor", label: "Impor & Pemeriksaan", icon: PackagePlus, testid: "nav-import" },
      { to: "/snapshot-stok", label: "Snapshot Stok (Ref)", icon: Archive, testid: "nav-stock-snapshot" },
    ],
    adminOnly: true,
  },
];

const RAIL_CONTROL = "min-h-11 border-border bg-card text-foreground hover:bg-muted focus-visible:ring-ring";

const ROUTE_TITLES = Object.fromEntries(
  NAV_GROUPS.flatMap((group) => group.items.map((item) => [item.to, { group: group.label, label: item.label }]))
);

function NavLinks({ user, onNavigate }: { user: User; onNavigate?: () => void }) {
  return (
    <nav aria-label="Navigasi utama" className="space-y-5 px-3 pb-5">
      {NAV_GROUPS.filter((group) => !group.adminOnly || user.role === "admin").map((group) => (
        <div key={group.label}>
          <p className="mb-1.5 px-3 text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">{group.label}</p>
          <div className="space-y-0.5">
            {group.items.map(({ to, label, icon: Icon, testid }) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/"}
                data-testid={testid}
                onClick={onNavigate}
                className={({ isActive }) =>
                  cn(
                    "flex min-h-11 items-center gap-3 rounded-xl px-3 py-2 text-[0.875rem] font-medium leading-5 transition-all focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
                    isActive
                      ? "bg-sidebar-accent text-sidebar-accent-foreground font-semibold shadow-2xs ring-1 ring-primary/20"
                      : "text-sidebar-foreground hover:bg-muted hover:text-foreground"
                  )
                }
              >
                <Icon aria-hidden="true" className="size-[18px] shrink-0" strokeWidth={1.85} />
                <span className="min-w-0 break-words">{label}</span>
              </NavLink>
            ))}
          </div>
        </div>
      ))}
    </nav>
  );
}

function Brand() {
  return (
    <div className="mx-3 mb-4 mt-4 flex items-center gap-3 rounded-xl border border-sidebar-border bg-muted/50 px-3 py-2.5">
      <div className="grid size-10 shrink-0 place-items-center overflow-hidden rounded-lg bg-slate-900 p-1">
        <img
          src={`${import.meta.env.BASE_URL}LOGOWEB-removebg-preview.png`}
          alt="Perkasa Jaya, Dunlop Shop"
          className="size-full object-contain"
          width="36"
          height="36"
        />
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5">
          <p className="truncate font-heading text-sm font-bold tracking-tight text-foreground">Perkasa Jaya</p>
          <span className="rounded-md bg-primary/10 px-1.5 py-0.5 text-[10px] font-bold text-primary">ERP</span>
        </div>
        <p className="truncate text-[11px] font-medium text-muted-foreground">BengKasir Workspace</p>
      </div>
    </div>
  );
}

function UserBox({ user }: { user: User }) {
  return (
    <div className="border-t border-sidebar-border px-3 py-3">
      <div className="flex items-center gap-2.5 rounded-xl px-1.5 py-1">
        <div aria-hidden="true" className="grid size-9 shrink-0 place-items-center rounded-lg bg-primary/12 text-sm font-bold text-primary ring-1 ring-primary/25">
          {user.name.charAt(0).toUpperCase()}
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold leading-5 text-foreground" data-testid="sidebar-user-name">
            {user.name}
          </p>
          <p className="text-[11px] font-medium text-muted-foreground" data-testid="sidebar-user-role">{user.role === "admin" ? "Admin" : "Kasir"}</p>
        </div>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className={cn("size-11 shrink-0", RAIL_CONTROL)}
          data-testid="logout-button"
          onClick={() => endSession()}
          aria-label="Keluar dari akun"
          title="Keluar dari akun"
        >
          <LogOut aria-hidden="true" className="size-[18px]" />
        </Button>
      </div>
    </div>
  );
}

export default function AppShell() {
  const me = useMe();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  if (me.isPending) {
    return (
      <div className="grid min-h-svh place-items-center bg-background text-foreground">
        <LoadingBlock label="Memuat sesi..." className="w-72 max-w-[calc(100vw-32px)]" />
      </div>
    );
  }
  if (me.isError || !me.data) return <Navigate to="/login" replace />;

  const routeInfo = ROUTE_TITLES[location.pathname] ?? { group: "Perkasa Jaya", label: "Workspace" };

  return (
    <div className="min-h-svh bg-background text-foreground">
      <a
        href="#main-content"
        data-testid="skip-to-content"
        className="sr-only fixed left-4 top-3 z-[100] rounded-md bg-[#f59e0b] px-4 py-3 font-semibold text-slate-950 focus:not-sr-only focus:outline-2 focus:outline-offset-2 focus:outline-slate-950"
        onClick={(event) => {
          event.preventDefault();
          const main = document.getElementById("main-content");
          main?.focus();
          main?.scrollIntoView();
        }}
      >
        Lewati ke isi halaman
      </a>

      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[256px] flex-col border-r border-sidebar-border bg-sidebar lg:flex print:hidden">
        <Brand />
        <div className="min-h-0 flex-1 overflow-y-auto">
          <NavLinks user={me.data} />
        </div>
        <UserBox user={me.data} />
      </aside>

      <header className="sticky top-0 z-40 flex min-h-16 items-center gap-2 border-b border-sidebar-border bg-sidebar/95 px-3 py-2 text-foreground backdrop-blur-md lg:hidden print:hidden">
        <Button
          type="button"
          variant="ghost"
          className={cn("h-11 gap-2 px-3", RAIL_CONTROL)}
          data-testid="mobile-nav-button"
          aria-controls="mobile-navigation"
          aria-expanded={mobileNavOpen}
          onClick={() => setMobileNavOpen(true)}
        >
          <Menu aria-hidden="true" className="size-[18px]" />
          Menu
        </Button>
        <p className="min-w-0 flex-1 truncate font-heading text-base font-semibold leading-5">Perkasa Jaya</p>
        <ThemeToggle compact className={RAIL_CONTROL} />
        <Sheet open={mobileNavOpen} onOpenChange={setMobileNavOpen}>
          <SheetContent
            id="mobile-navigation"
            side="left"
            showCloseButton={false}
            className="gap-0 border-sidebar-border bg-sidebar p-0 text-foreground"
            style={{ width: "min(300px, calc(100vw - 24px))", maxWidth: "calc(100vw - 24px)" }}
            data-testid="mobile-nav-drawer"
          >
            <SheetTitle className="sr-only">Menu Perkasa Jaya</SheetTitle>
            <Brand />
            <SheetClose
              data-testid="mobile-nav-close"
              render={<Button type="button" variant="ghost" size="icon" className={cn("absolute right-3 top-4 size-11", RAIL_CONTROL)} aria-label="Tutup menu" />}
            >
              <X aria-hidden="true" className="size-5" />
            </SheetClose>
            <div className="min-h-0 flex-1 overflow-y-auto">
              <NavLinks user={me.data} onNavigate={() => setMobileNavOpen(false)} />
            </div>
            <UserBox user={me.data} />
          </SheetContent>
        </Sheet>
      </header>

      <main id="main-content" tabIndex={-1} className="min-w-0 outline-offset-[-4px] focus-visible:outline-2 focus-visible:outline-ring lg:pl-[256px]">
        <div className="sticky top-0 z-20 hidden h-14 items-center justify-between gap-4 border-b border-border bg-card/85 px-6 backdrop-blur-md lg:flex print:hidden">
          <div className="flex min-w-0 items-center gap-2 text-sm">
            <span className="text-muted-foreground">{routeInfo.group}</span>
            <span aria-hidden="true" className="text-muted-foreground/60">/</span>
            <span className="truncate font-semibold text-foreground">{routeInfo.label}</span>
          </div>
          <div className="flex items-center gap-2">
            {location.pathname !== "/pos" && (
              <Button size="sm" className="min-h-9 gap-1.5 text-xs font-semibold shadow-2xs" onClick={() => navigate("/pos")}>
                <ShoppingCart className="size-3.5" />
                Buka Kasir POS
              </Button>
            )}
            <ThemeToggle compact />
          </div>
        </div>
        <div key={location.pathname} className="min-h-[calc(100svh-64px)] min-w-0 lg:min-h-[calc(100svh-56px)]">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
