import { createClient } from "@supabase/supabase-js";
import { describe, expect, it, vi } from "vitest";

import { LEGACY_SAMPLE_MIGRATION_KEYS } from "@/data/legacy-sample-tasks";
import { SupabaseCourseRepository } from "@/data/supabase-course-repository";
import { SupabaseTaskRepository } from "@/data/supabase-task-repository";
import { migrateLocalWorkspaceToCloud } from "@/data/workspace-migration";
import type { Database } from "@/lib/supabase/database.types";
import type { Course } from "@/types/course";
import type { Task } from "@/types/task";

type Table = "tasks" | "courses";
type Row = Record<string, unknown> & { id: string; user_id: string };
const timestamp = "2026-11-13T00:00:00.000Z";
const task: Task = {
  id: "guest-task", title: "Private assignment", description: "Private notes",
  category: "CS301", dueDate: "2026-11-20", dueTime: null, completed: false,
  createdAt: timestamp, updatedAt: timestamp,
};
const course: Course = {
  id: "guest-course", code: "CS301", name: "Project", createdAt: timestamp, updatedAt: timestamp,
};

function taskRow(id: string, owner: string, extra: Record<string, unknown> = {}): Row {
  return {
    id, user_id: owner, title: task.title, description: task.description,
    category: task.category, priority: "medium", due_date: task.dueDate,
    due_time: null, completed: false, migration_key: null,
    created_at: timestamp, updated_at: timestamp, ...extra,
  };
}
function courseRow(id: string, owner: string, extra: Record<string, unknown> = {}): Row {
  return {
    id, user_id: owner, code: course.code, name: course.name, dedupe_key: "cs301",
    created_at: timestamp, updated_at: timestamp, ...extra,
  };
}

/**
 * Exercise the real SDK's lazy request/token handling against a small HTTP
 * transport that models the checked-in owner RLS and auth.uid() defaults.
 * This verifies adapter behavior; it does not verify a deployed database.
 */
function createBackend() {
  const rows: Record<Table, Row[]> = { tasks: [], courses: [] };
  let account = "account-a";
  let sequence = 0;
  let afterRequest: ((table: Table, method: string, url: URL) => void) | undefined;
  const requests: { table: Table; method: string; account: string }[] = [];

  const fetcher: typeof fetch = async (input, init) => {
    const url = new URL(input instanceof Request ? input.url : String(input));
    const table = url.pathname.split("/").at(-1) as Table;
    if (!(table in rows)) throw new Error("Unexpected network request");
    const method = init?.method ?? "GET";
    const headers = new Headers(init?.headers);
    const caller = headers.get("Authorization")?.replace(/^Bearer /, "") ?? "";
    requests.push({ table, method, account: caller });
    const matches = (row: Row) => row.user_id === caller &&
      [...url.searchParams].every(([key, value]) => {
        if (value.startsWith("eq.")) return String(row[key]) === value.slice(3);
        if (value.startsWith("in.(")) {
          return value.slice(4, -1).split(",").map((item) => item.replace(/^"|"$/g, "")).includes(String(row[key]));
        }
        return true;
      });
    let result: Row[] = [];
    let failure: { code: string; message: string; details: string } | undefined;
    if (method === "POST") {
      const body = JSON.parse(String(init?.body));
      const inputs: Record<string, unknown>[] = Array.isArray(body) ? body : [body];
      if (inputs.some((value) => (value.user_id ?? caller) !== caller)) {
        failure = { code: "42501", message: "new row violates row-level security policy", details: "" };
      } else {
        for (const value of inputs) {
          const owner = String(value.user_id ?? caller);
          const dedupe = String(value.code || value.name || "").trim().toLowerCase();
          const duplicate = rows[table].find((row) => row.user_id === owner &&
            (table === "courses" ? row.dedupe_key === dedupe :
              value.migration_key && row.migration_key === value.migration_key));
          if (duplicate && headers.get("Prefer")?.includes("resolution=ignore-duplicates")) continue;
          const row = table === "tasks"
            ? taskRow("new-" + ++sequence, owner, value)
            : courseRow("new-" + ++sequence, owner, { ...value, dedupe_key: dedupe });
          rows[table].push(row);
          result.push(row);
        }
      }
    } else {
      result = rows[table].filter(matches);
      if (method === "PATCH") {
        const body = JSON.parse(String(init?.body));
        result.forEach((row) => Object.assign(row, body));
      } else if (method === "DELETE") {
        rows[table] = rows[table].filter((row) => !result.includes(row));
      }
    }
    let body: unknown = result;
    let status = failure ? 403 : 200;
    if (failure) body = failure;
    else if (headers.get("Accept")?.includes("application/vnd.pgrst.object+json")) {
      if (result.length === 1) body = result[0];
      else {
        status = 406;
        body = { code: "PGRST116", message: "Expected one row", details: "The result contains " + result.length + " rows" };
      }
    }
    // Freeze the response before simulating an auth event between HTTP requests.
    const response = new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    afterRequest?.(table, method, url);
    return response;
  };
  const client = createClient<Database>("https://taskflow.example.invalid", "public-test-key", {
    accessToken: async () => account,
    global: { fetch: fetcher },
    auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false },
  });
  return {
    rows, requests,
    tasks: new SupabaseTaskRepository("account-a", { client }),
    courses: new SupabaseCourseRepository("account-a", { client }),
    switchAccount(value = "account-b") { account = value; },
    onRequest(callback: typeof afterRequest) { afterRequest = callback; },
  };
}

describe("captured account boundaries through Supabase requests", () => {
  it("does not list another account's tasks or delete its legacy samples", async () => {
    const backend = createBackend();
    backend.rows.tasks.push(taskRow("b-task", "account-b"),
      taskRow("b-legacy", "account-b", { migration_key: LEGACY_SAMPLE_MIGRATION_KEYS[0] }));
    backend.switchAccount();
    await expect(backend.tasks.getTasks()).resolves.toEqual([]);
    expect(backend.rows.tasks).toHaveLength(2);
  });

  it("does not return another account's task by id", async () => {
    const backend = createBackend();
    backend.rows.tasks.push(taskRow("b-task", "account-b"));
    backend.switchAccount();
    await expect(backend.tasks.getTask("b-task")).resolves.toBeNull();
    await expect(backend.tasks.updateTask("b-task", {})).rejects.toMatchObject({ code: "not_found" });
  });

  it.each(["create", "import"] as const)("rejects task %s after an account switch", async (operation) => {
    const backend = createBackend();
    backend.switchAccount();
    const pending = operation === "create" ? backend.tasks.createTask(task) : backend.tasks.importTasks([task]);
    await expect(pending).rejects.toThrow("row-level security");
    expect(backend.rows.tasks).toEqual([]);
  });

  it.each(["update", "delete"] as const)("does not %s another account's task", async (operation) => {
    const backend = createBackend();
    backend.rows.tasks.push(taskRow("b-task", "account-b"));
    backend.switchAccount();
    const pending = operation === "update"
      ? backend.tasks.updateTask("b-task", { title: "Wrong account" }) : backend.tasks.deleteTask("b-task");
    await expect(pending).rejects.toMatchObject({ code: "not_found" });
    expect(backend.rows.tasks).toEqual([taskRow("b-task", "account-b")]);
  });

  it("does not list another account's courses", async () => {
    const backend = createBackend();
    backend.rows.courses.push(courseRow("b-course", "account-b"));
    backend.switchAccount();
    await expect(backend.courses.getCourses()).resolves.toEqual([]);
  });

  it.each(["create", "import"] as const)("rejects course %s after an account switch", async (operation) => {
    const backend = createBackend();
    backend.switchAccount();
    const pending = operation === "create" ? backend.courses.createCourse(course) : backend.courses.importCourses([course]);
    await expect(pending).rejects.toThrow("row-level security");
    expect(backend.rows.courses).toEqual([]);
  });

  it.each(["update", "delete"] as const)("does not %s another account's course", async (operation) => {
    const backend = createBackend();
    backend.rows.courses.push(courseRow("b-course", "account-b"));
    backend.switchAccount();
    const pending = operation === "update"
      ? backend.courses.updateCourse("b-course", { name: "Wrong account" }) : backend.courses.deleteCourse("b-course");
    await expect(pending).rejects.toMatchObject({ code: "not_found" });
    expect(backend.rows.courses).toEqual([courseRow("b-course", "account-b")]);
  });

  it("rechecks course ownership at the write after an account switch during its pre-read", async () => {
    const backend = createBackend();
    backend.rows.courses.push(courseRow("a-course", "account-a"));
    backend.onRequest((table, method) => {
      if (table === "courses" && method === "GET") backend.switchAccount();
    });
    await expect(backend.courses.updateCourse("a-course", { name: "Edited" }))
      .rejects.toMatchObject({ code: "not_found" });
    expect(backend.rows.courses[0].name).toBe("Project");
  });

  it("rejects an account switch after the course import preflight", async () => {
    const backend = createBackend();
    backend.onRequest((table, method) => {
      if (table === "courses" && method === "GET") backend.switchAccount();
    });
    await expect(backend.courses.importCourses([course])).rejects.toThrow("row-level security");
    expect(backend.rows.courses).toEqual([]);
  });

  it("does not verify a task import against another account's matching migration key", async () => {
    const backend = createBackend();
    backend.rows.tasks.push(taskRow("b-copy", "account-b", { migration_key: "local-v1:" + task.id }));
    backend.onRequest((table, method) => {
      if (table === "tasks" && method === "POST") backend.switchAccount();
    });
    await expect(backend.tasks.importTasks([task])).rejects.toThrow("could not verify");
    expect(backend.rows.tasks.map((row) => row.user_id)).toEqual(["account-b", "account-a"]);
  });

  it("keeps both guest sources when the account changes between workspace import stages", async () => {
    const backend = createBackend();
    const source = {
      getMigrationTasks: async () => [task], getMigrationCourses: async () => [course],
      clearMigrationTasks: vi.fn(async () => undefined), clearMigrationCourses: vi.fn(async () => undefined),
      replaceMigrationTasks: vi.fn(async () => undefined), replaceMigrationCourses: vi.fn(async () => undefined),
    };
    backend.onRequest((table, method, url) => {
      if (table === "tasks" && method === "GET" && url.searchParams.has("migration_key")) backend.switchAccount();
    });
    await expect(migrateLocalWorkspaceToCloud(source, backend)).rejects.toThrow("row-level security");
    expect(backend.rows.tasks.every((row) => row.user_id === "account-a")).toBe(true);
    expect(backend.rows.courses).toEqual([]);
    expect(source.clearMigrationTasks).not.toHaveBeenCalled();
    expect(source.clearMigrationCourses).not.toHaveBeenCalled();
  });

  it("preserves same-account CRUD and missing-record semantics", async () => {
    const backend = createBackend();
    const createdTask = await backend.tasks.createTask({ ...task, title: "  Assignment  " });
    expect(createdTask.title).toBe("Assignment");
    await expect(backend.tasks.updateTask(createdTask.id, {})).resolves.toEqual(createdTask);
    await expect(backend.tasks.updateTask(createdTask.id, { completed: true })).resolves.toMatchObject({ completed: true });
    await backend.tasks.deleteTask(createdTask.id);
    await expect(backend.tasks.getTask(createdTask.id)).resolves.toBeNull();

    const createdCourse = await backend.courses.createCourse(course);
    await expect(backend.courses.updateCourse(createdCourse.id, { name: "  Updated course  " }))
      .resolves.toMatchObject({ name: "Updated course" });
    await backend.courses.deleteCourse(createdCourse.id);
    await expect(backend.courses.deleteCourse(createdCourse.id)).rejects.toMatchObject({ code: "not_found" });
  });

  it("preserves same-account migration retries and course conflict errors", async () => {
    const backend = createBackend();
    await backend.tasks.importTasks([task]);
    await backend.tasks.importTasks([task]);
    await backend.courses.importCourses([course]);
    await backend.courses.importCourses([course]);
    expect(backend.rows.tasks).toHaveLength(1);
    expect(backend.rows.courses).toHaveLength(1);
    await expect(backend.courses.importCourses([{ ...course, name: "Different" }]))
      .rejects.toMatchObject({ code: "duplicate" });
    const requestCount = backend.requests.length;
    await expect(backend.tasks.importTasks([])).resolves.toEqual([]);
    await expect(backend.courses.importCourses([])).resolves.toEqual([]);
    expect(backend.requests).toHaveLength(requestCount);
  });
});
