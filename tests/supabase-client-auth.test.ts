import { expect, it, vi } from "vitest";

import { createClient } from "@supabase/supabase-js";
import { createSupabaseBrowserClient } from "@/lib/supabase/client";

vi.mock("@supabase/supabase-js", () => ({ createClient: vi.fn() }));

it("disables URL session import while keeping stored sessions and refresh enabled", () => {
  vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "https://taskflow.example.invalid");
  vi.stubEnv("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "public-test-key");
  try {
    createSupabaseBrowserClient();
    expect(createClient).toHaveBeenCalledWith(
      "https://taskflow.example.invalid",
      "public-test-key",
      { auth: { detectSessionInUrl: false, persistSession: true, autoRefreshToken: true } },
    );
  } finally {
    vi.unstubAllEnvs();
  }
});
