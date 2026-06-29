"use client";

import { useEffect, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, CreditCard, Loader2, Zap, AlertCircle } from "lucide-react";
import { billingApi } from "@/lib/api";
import { useAuthStore } from "@/store/auth";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

interface Plan {
  id: string;
  name: string;
  price: number | null;
  currency: string;
  meetings_per_month: number | null;
  max_members: number | null;
  storage_mb: number | null;
}

const CURRENCY_SYMBOL: Record<string, string> = { usd: "$", inr: "₹" };
const sym = (c?: string) => CURRENCY_SYMBOL[(c ?? "usd").toLowerCase()] ?? "";

interface Overview {
  plan: string;
  status: string;
  cancel_at_period_end: boolean;
  current_period_end: string | null;
  limits: { meetings_per_month: number | null; max_members: number | null; storage_mb: number | null; price_usd: number | null };
  usage: { meetings_this_month: number; storage_mb: number; members: number };
}

const PLAN_ORDER = ["free", "pro", "business", "enterprise"];

function fmtStorage(mb: number | null): string {
  if (mb === null) return "Unlimited";
  return mb >= 1024 ? `${(mb / 1024).toFixed(mb % 1024 === 0 ? 0 : 1)} GB` : `${mb} MB`;
}
function fmtLimit(n: number | null): string {
  return n === null ? "Unlimited" : n.toLocaleString();
}

/** A labelled usage bar. limit=null means unlimited (no fill). */
function Meter({ label, used, limit, format }: { label: string; used: number; limit: number | null; format?: (n: number) => string }) {
  const f = format ?? ((n: number) => n.toLocaleString());
  const pct = limit && limit > 0 ? Math.min(100, (used / limit) * 100) : 0;
  const over = limit !== null && used >= limit;
  return (
    <div>
      <div className="mb-1 flex items-center justify-between text-sm">
        <span className="text-gray-600">{label}</span>
        <span className={over ? "font-medium text-red-600" : "text-gray-500"}>
          {f(used)} <span className="text-gray-400">/ {limit === null ? "∞" : f(limit)}</span>
        </span>
      </div>
      <div className="h-2 w-full overflow-hidden rounded-full bg-gray-100">
        <div
          className={`h-full rounded-full transition-all ${over ? "bg-red-500" : "bg-emerald-500"}`}
          style={{ width: limit === null ? "8%" : `${pct}%` }}
        />
      </div>
    </div>
  );
}

export function Billing() {
  const qc = useQueryClient();
  const { activeWorkspaceId } = useAuthStore();
  const [banner, setBanner] = useState<{ kind: "success" | "cancel"; msg: string } | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Read ?checkout=success|cancel from the Stripe redirect (avoids Suspense reqs of useSearchParams).
  useEffect(() => {
    const p = new URLSearchParams(window.location.search).get("checkout");
    if (p === "success") {
      setBanner({ kind: "success", msg: "Payment successful — your plan is being updated." });
      qc.invalidateQueries({ queryKey: ["billing-subscription"] });
    } else if (p === "cancel") {
      setBanner({ kind: "cancel", msg: "Checkout canceled. No changes were made." });
    }
    if (p) window.history.replaceState({}, "", "/billing");
  }, [qc]);

  const { data: subRes, isLoading: subLoading } = useQuery<{ data: Overview }>({
    queryKey: ["billing-subscription", activeWorkspaceId],
    queryFn: () => billingApi.subscription(activeWorkspaceId!),
    enabled: !!activeWorkspaceId,
  });

  const { data: plansRes } = useQuery<{ data: { plans: Plan[] } }>({
    queryKey: ["billing-plans"],
    queryFn: () => billingApi.plans(),
  });

  const checkout = useMutation({
    mutationFn: (plan: string) => billingApi.checkout(activeWorkspaceId!, plan),
    onSuccess: (res) => {
      const url = (res.data as { url?: string }).url;
      if (url) window.location.href = url;
    },
    onError: (e: unknown) => {
      const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setActionError(detail ?? "Could not start checkout. Is Stripe configured?");
    },
  });

  const portal = useMutation({
    mutationFn: () => billingApi.portal(activeWorkspaceId!),
    onSuccess: (res) => {
      const url = (res.data as { url?: string }).url;
      if (url) window.location.href = url;
    },
    onError: (e: unknown) => {
      const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setActionError(detail ?? "Could not open the billing portal.");
    },
  });

  if (!activeWorkspaceId) {
    return (
      <div className="rounded-xl border border-dashed border-gray-300 p-8 text-center text-sm text-gray-500">
        Select a workspace to manage billing.
      </div>
    );
  }

  const ov = subRes?.data;
  const plans = (plansRes?.data.plans ?? []).slice().sort((a, b) => PLAN_ORDER.indexOf(a.id) - PLAN_ORDER.indexOf(b.id));
  const currentPlan = ov?.plan ?? "free";
  const isPaid = currentPlan === "pro" || currentPlan === "business";

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      {banner && (
        <div
          className={`flex items-center gap-2 rounded-xl border p-4 text-sm ${
            banner.kind === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-700"
              : "border-gray-200 bg-gray-50 text-gray-600"
          }`}
        >
          {banner.kind === "success" ? <Check className="h-4 w-4" /> : <AlertCircle className="h-4 w-4" />}
          {banner.msg}
        </div>
      )}

      {actionError && (
        <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          <AlertCircle className="h-4 w-4" /> {actionError}
        </div>
      )}

      {/* Current plan + usage */}
      <div className="rounded-2xl border border-gray-200 bg-white p-6 shadow-sm">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-gray-400">Current plan</p>
            <div className="mt-1 flex items-center gap-2">
              <h3 className="text-2xl font-semibold capitalize text-gray-900">{currentPlan}</h3>
              {ov && (
                <Badge variant={ov.status === "active" ? "success" : ov.status === "past_due" ? "destructive" : "secondary"}>
                  {ov.status}
                </Badge>
              )}
              {ov?.cancel_at_period_end && <Badge variant="warning">Cancels at period end</Badge>}
            </div>
          </div>
          {isPaid && (
            <Button variant="outline" onClick={() => { setActionError(null); portal.mutate(); }} disabled={portal.isPending}>
              {portal.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <CreditCard className="mr-2 h-4 w-4" />}
              Manage billing
            </Button>
          )}
        </div>

        {subLoading || !ov ? (
          <div className="space-y-3">
            <div className="h-8 animate-pulse rounded bg-gray-100" />
            <div className="h-8 animate-pulse rounded bg-gray-100" />
          </div>
        ) : (
          <div className="grid gap-5 sm:grid-cols-3">
            <Meter label="Meetings this month" used={ov.usage.meetings_this_month} limit={ov.limits.meetings_per_month} />
            <Meter label="Storage" used={ov.usage.storage_mb} limit={ov.limits.storage_mb} format={(n) => fmtStorage(Math.round(n))} />
            <Meter label="Members" used={ov.usage.members} limit={ov.limits.max_members} />
          </div>
        )}
      </div>

      {/* Plan cards */}
      <div>
        <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-gray-500">Plans</h3>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          {plans.map((plan) => {
            const isCurrent = plan.id === currentPlan;
            const isEnterprise = plan.id === "enterprise";
            const isPurchasable = plan.id === "pro" || plan.id === "business";
            return (
              <div
                key={plan.id}
                className={`flex flex-col rounded-2xl border p-5 shadow-sm ${
                  isCurrent ? "border-emerald-300 ring-1 ring-emerald-200" : "border-gray-200 bg-white"
                }`}
              >
                <div className="mb-3 flex items-center justify-between">
                  <h4 className="text-lg font-semibold text-gray-900">{plan.name}</h4>
                  {isCurrent && <Badge variant="success">Current</Badge>}
                </div>
                <div className="mb-4">
                  {isEnterprise ? (
                    <span className="text-2xl font-bold text-gray-900">Custom</span>
                  ) : (
                    <>
                      <span className="text-3xl font-bold text-gray-900">
                        {sym(plan.currency)}{plan.price?.toLocaleString()}
                      </span>
                      <span className="text-sm text-gray-500">/mo</span>
                    </>
                  )}
                </div>
                <ul className="mb-5 flex-1 space-y-2 text-sm text-gray-600">
                  <li className="flex items-center gap-2"><Check className="h-4 w-4 text-emerald-500" /> {fmtLimit(plan.meetings_per_month)} meetings/mo</li>
                  <li className="flex items-center gap-2"><Check className="h-4 w-4 text-emerald-500" /> {fmtLimit(plan.max_members)} members</li>
                  <li className="flex items-center gap-2"><Check className="h-4 w-4 text-emerald-500" /> {fmtStorage(plan.storage_mb)} storage</li>
                </ul>

                {isCurrent ? (
                  <Button variant="outline" disabled className="w-full">Current plan</Button>
                ) : isEnterprise ? (
                  <a href="mailto:sales@meetingmind.ai?subject=Enterprise%20plan" className="w-full">
                    <Button variant="outline" className="w-full">Contact sales</Button>
                  </a>
                ) : isPurchasable ? (
                  <Button
                    className="w-full"
                    onClick={() => { setActionError(null); checkout.mutate(plan.id); }}
                    disabled={checkout.isPending}
                  >
                    {checkout.isPending && checkout.variables === plan.id ? (
                      <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                    ) : (
                      <Zap className="mr-2 h-4 w-4" />
                    )}
                    {isPaid ? "Switch plan" : "Upgrade"}
                  </Button>
                ) : (
                  <Button variant="outline" disabled className="w-full">Included</Button>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
