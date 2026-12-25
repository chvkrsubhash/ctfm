export type Phase = "draft" | "upcoming" | "registration_open" | "live" | "ended" | "archived";
export type Person = { id: string; username: string; display_name: string | null; country: string | null };
export type Me = Person & {
  email: string; bio: string | null; website: string | null; is_verified: boolean; totp_enabled: boolean;
  roles: string[]; created_at: string; backup_codes_left: number;
};
export type Site = { platform_name: string; registration_open: boolean; maintenance_mode: boolean; email_enabled: boolean };
export type Page<T> = { items: T[]; total: number; page: number; pages: number };
export type EventSummary = {
  id: string; name: string; slug: string; description: string | null; phase: Phase;
  start_date: string | null; end_date: string | null; registration_start: string | null; registration_end: string | null;
  registration_is_open: boolean; team_size: number; scoring_type: "static" | "dynamic"; max_teams: number | null;
  require_approval: boolean; leaderboard_status: "live" | "frozen" | "final"; visibility: "public" | "private" | "invite_only";
};
export type EventFull = EventSummary & {
  rules: string | null; status: Phase; max_participants: number | null; submission_rate_limit: number;
  dynamic_score_initial: number; dynamic_score_minimum: number; dynamic_score_decay: number; needs_approval_setting: boolean;
  counts: { participants: number; teams: number; challenges: number };
};
export type Team = {
  id: string; name: string; description: string | null; country: string | null; is_private: boolean; is_disqualified: boolean;
  owner_id: string; members: (Person & { role: "owner" | "member" })[]; rank: number | null; points: number; solves: number;
  join_code?: string; is_owner?: boolean; disqualification_reason?: string | null;
};
export type Place = {
  registration: "pending" | "approved" | "rejected" | null; team: Team | null; is_organiser: boolean; is_admin: boolean;
  invitations: { token: string; team: string }[];
};
export type Category = { id: string; name: string; color: string | null };
export type Challenge = {
  id: string; name: string; description: string | null; points: number; value: number; difficulty: Difficulty; solve_count: number;
  category: Category | null; solved_for: number | null;
  hints: { id: string; cost: number; is_unlocked: boolean; content: string | null }[];
  files: { id: string; name: string; size: number; url: string }[];
  status?: "draft" | "published" | "hidden" | "archived"; flags?: { id: string; is_case_sensitive: boolean }[]; author_id?: string;
};
export type Difficulty = "beginner" | "easy" | "medium" | "hard" | "insane";
export type Row = { team_id: string; team_name: string; country: string | null; members: number; points: number; solves: number; last_solve_at: string | null; rank: number };
export type Series = { team_id: string; team_name: string; steps: [string, number][] };
export type Board = Page<Row> & { mine: Row | null; chart: Series[]; starts: string | null; is_frozen: boolean; frozen_at: string | null; showing_live: boolean };
export type Announcement = { id: string; title: string; content: string; visibility: string; is_pinned: boolean; created_at: string };
export type Notice = { id: string; title: string; message: string | null; is_read: boolean; link: string | null; created_at: string };
