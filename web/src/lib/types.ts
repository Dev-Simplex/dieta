export type Nutrients = {
  kcal: number;
  carb_g: number;
  protein_g: number;
  fat_g: number;
  fiber_g: number | null;
  sodium_mg: number | null;
  missing: string[];
};

export type Targets = {
  bmr: number;
  tdee: number;
  computed_kcal: number;
  kcal: number;
  overridden: boolean;
  carb_g: number;
  protein_g: number;
  fat_g: number;
  fiber_g: number | null;
  water_ml: number | null;
};

export type EntryStatus = "planned" | "eaten_as_planned" | "adjusted" | "skipped" | "extra";

export type DiaryEntry = {
  id: string;
  food_id: string | null;
  recipe_id: string | null;
  name: string;
  status: EntryStatus;
  planned_grams: number | null;
  consumed_grams: number | null;
  estimated: boolean;
  source: string;
  note: string | null;
  consumed_at: string | null;
  nutrients: Nutrients;
};

export type DiarySlot = { id: string; name: string; entries: DiaryEntry[] };

export type Signal = { nutrient: "kcal" | "carb_g" | "protein_g" | "fat_g"; state: "ok" | "under" | "over"; delta: number };

export type DiaryDay = {
  opened: true;
  id: string;
  date: string;
  plan_day_id: string | null;
  closed_at: string | null;
  notes: string | null;
  target: Targets;
  water_ml: number;
  slots: DiarySlot[];
  balance: {
    consumed: Nutrients;
    pending: Nutrients;
    remaining: Nutrients;
    remaining_if_skip: Nutrients;
    has_estimates: boolean;
    signals: Signal[];
  };
  adherence: { done: number; planned: number; pct: number };
};

export type DiaryClosed = { opened: false; date: string; targets: Targets | null };
export type DiaryResponse = DiaryDay | DiaryClosed;

export type HistoryDay = {
  date: string;
  opened: boolean;
  consumed_kcal: number | null;
  pending_kcal?: number;
  target_kcal: number | null;
  closed: boolean;
  has_estimates?: boolean;
};

export type Food = {
  id: string;
  scope: "global" | "family" | "user";
  source: "taco" | "tbca" | "off" | "label" | "sheet" | "custom";
  name: string;
  brand: string | null;
  state: string;
  group_id: string | null;
  category: string | null;
  kcal: number;
  carb_g: number;
  protein_g: number;
  fat_g: number;
  fiber_g: number | null;
  sodium_mg: number | null;
  yield_factor: number | null;
  notes: string | null;
  portions?: { id: string; label: string; grams: number }[];
};

export type Slot = { id: string; name: string; position: number; default_time?: string | null };

export type SetupState = {
  has_profile: boolean;
  has_slots: boolean;
  has_goal: boolean;
  has_plan: boolean;
  done: boolean;
};
export type User = { id: string; email: string; name: string; has_password?: boolean };

export type PlanItem = {
  id: string;
  food_id: string | null;
  recipe_id: string | null;
  name: string;
  grams: number;
  nutrients: Nutrients;
};

export type PlanSlot = { id: string; name: string; items: PlanItem[]; total: Nutrients };

export type PlanDay = {
  id: string;
  name: string;
  notes: string | null;
  slots: PlanSlot[];
  total: Nutrients;
};

export type Week = { assignments: Record<string, { plan_day_id: string; name: string } | null> };

export type Macro = "carb" | "protein" | "fat";
export type FoodGroup = {
  id: string;
  slug: string;
  name: string;
  reference_macro: Macro;
  position: number;
};

export type Substitute = { food: Food; grams: number; delta: Nutrients; same_group: boolean };
export type Substitutes = {
  food: Food;
  grams: number;
  group: { id: string; slug: string; name: string; reference_macro: Macro } | null;
  items: Substitute[];
};

export type Profile = { sex: "male" | "female"; birth_date: string; height_cm: number };

export type GoalPeriod = {
  id: string;
  starts_on: string;
  ends_on: string | null;
  weight_kg: number;
  bmr_formula: "mifflin" | "harris" | "katch";
  activity_factor: number;
  body_fat_pct: number | null;
  adjustment_kcal: number;
  adjustment_pct: number;
  target_kcal_override: number | null;
  split_mode: "percent" | "g_per_kg";
  carb_pct: number | null;
  protein_pct: number | null;
  fat_pct: number | null;
  protein_g_per_kg: number | null;
  fat_g_per_kg: number | null;
  fiber_g: number | null;
  water_ml: number | null;
  notes: string | null;
};

export type CurrentGoal = { on: string; period: GoalPeriod; targets: Targets };

/* Corpo */
export type Weighing = { date: string; kg: number; note: string | null; trend_kg: number | null };
export type WeightSeries = {
  days: Weighing[];
  last: { date: string; kg: number; note: string | null } | null;
  trend_kg: number | null;
  weekly_change_kg: number | null;
  count: number;
};
export type Measurement = {
  id: string;
  date: string;
  note: string | null;
  neck_cm: number | null;
  chest_cm: number | null;
  waist_cm: number | null;
  abdomen_cm: number | null;
  hips_cm: number | null;
  arm_l_cm: number | null;
  arm_r_cm: number | null;
  thigh_l_cm: number | null;
  thigh_r_cm: number | null;
  calf_cm: number | null;
  body_fat_pct_manual: number | null;
  body_fat_pct: number | null;
};
export type BodySummary = {
  last_weight: { date: string; kg: number; note: string | null } | null;
  trend_kg: number | null;
  weekly_change_kg: number | null;
  bmi: number | null;
  goal_weight_kg: number | null;
  last_measurement: Measurement | null;
  weighings: number;
};

/* Receitas */
export type RecipeItem = {
  id: string;
  food_id: string | null;
  sub_recipe_id: string | null;
  name: string;
  grams: number;
};
export type Recipe = {
  id: string;
  scope: "user" | "family";
  name: string;
  yield_g: number | null;
  servings: number | null;
  instructions: string | null;
  archived_at: string | null;
  items: RecipeItem[];
  total_grams: number;
  raw_grams: number;
  total: Nutrients;
  serving: { grams: number; nutrients: Nutrients } | null;
};

/* Treino */
export type Exercise = {
  id: string;
  scope: "global" | "user";
  name: string;
  muscle_group: string | null;
  equipment: string | null;
  kind: "strength" | "cardio" | "mobility";
  /** chave do catálogo; os exercícios da pessoa não têm */
  external_id: string | null;
};
export type ProgressionKind = "none" | "linear" | "double" | "triple";
export type ProgressionSuggestion = {
  kind: ProgressionKind;
  action: "repeat" | "add_load" | "add_reps" | "add_set";
  sets: number;
  reps: number;
  load_kg: number | null;
  reason: string;
};
export type RoutineExercise = {
  id: string;
  exercise_id: string;
  name: string;
  muscle_group: string | null;
  kind: Exercise["kind"];
  target_sets: number | null;
  target_reps: number | null;
  target_rest_s: number | null;
  notes: string | null;
  progression_type: ProgressionKind;
  rep_min: number | null;
  rep_max: number | null;
  set_min: number | null;
  set_max: number | null;
  load_step_kg: number;
};
export type Routine = {
  id: string;
  name: string;
  notes: string | null;
  archived_at: string | null;
  exercises: RoutineExercise[];
};
export type RecordKind = "load" | "one_rm" | "volume";
export type WorkoutSet = {
  id: string;
  exercise_id: string;
  set_no: number;
  reps: number | null;
  load_kg: number | null;
  rpe: number | null;
  done: boolean;
  is_warmup: boolean;
  one_rm_kg: number | null;
  one_rm_brzycki_kg: number | null;
  /** Recordes que a série bate contra as sessões anteriores; só vem nas séries da sessão. */
  records?: RecordKind[];
};
export type WorkoutExercise = {
  exercise_id: string;
  name: string;
  muscle_group: string | null;
  kind: Exercise["kind"];
  external_id: string | null;
  sets: WorkoutSet[];
  previous: { date: string; sets: WorkoutSet[] } | null;
  progression: ProgressionSuggestion | null;
};
export type Workout = {
  id: string;
  date: string;
  routine_id: string | null;
  routine_name?: string | null;
  started_at: string | null;
  ended_at: string | null;
  rpe: number | null;
  notes: string | null;
  exercises: WorkoutExercise[];
  volume_kg: number;
  volume_by_muscle: Record<string, number>;
  sets_done: number;
};
export type TrainingSummary = {
  week_start: string;
  week_volume_kg: number;
  week_volume_by_muscle: Record<string, number>;
  week_workouts: number;
  records: { exercise_id: string; name: string; reps: number | null; load_kg: number | null; one_rm_kg: number | null }[];
  open_workout: { id: string; date: string } | null;
};

export type CopilotKind =
  | "in_progress" | "improved" | "below" | "done" | "away" | "planned" | "missed_yesterday" | "rest" | "empty"
  | "ahead" | "same" | "behind" | "first";
export type CopilotMessage = { kind: CopilotKind; title: string; text: string };
export type CopilotQuoteData = { text: string; author: string; source: string };
export type CopilotMetrics = { training_days: number; sets_done: number; volume_kg: number; diary_days: number };
export type CopilotPeriod = {
  from: string;
  to: string;
  previous_from: string;
  previous_to: string;
  current: CopilotMetrics;
  previous: CopilotMetrics;
  message: CopilotMessage;
};
export type CopilotSummary = {
  day: CopilotPeriod & { improved_exercises: string[]; quote?: CopilotQuoteData };
  week: CopilotPeriod;
  month: CopilotPeriod;
  year: CopilotPeriod;
};

export type MuscleMap = {
  from: string;
  to: string;
  sex: "male" | "female";
  /** séries por região do boneco, só as com valor (slug do MuscleMap → séries, 1 casa) */
  regions: Record<string, number>;
  unmapped_sets: number;
};

export type TrainingCalendarDay = {
  date: string;
  planned: boolean;
  attended: boolean;
  manual: boolean;
  workout: boolean;
  overridden: boolean;
  status: "done" | "missed" | "pending" | "rest";
};
export type TrainingCalendarMonth = {
  year: number;
  month: number;
  today: string;
  days: TrainingCalendarDay[];
};
export type TrainingSchedule = { weekdays: number[]; effective_from: string | null };
export type TrainingFrequency = {
  week: { visits: number; planned_elapsed: number; planned_done: number };
  month: { visits: number; planned_elapsed: number; planned_done: number };
  year: { visits: number; planned_elapsed: number; planned_done: number };
};

/* Preparo e compras */
export type PrepItem = {
  id: string;
  food_id: string;
  name: string;
  grams_cooked: number;
  grams_raw: number;
  yield_known: boolean;
  packages: number | null;
  storage: "fridge" | "freezer" | "pantry";
  done: boolean;
};
export type ShoppingItem = {
  id: string;
  food_id: string | null;
  name: string;
  quantity: number | null;
  unit: string | null;
  price: number | null;
  checked: boolean;
};
export type PrepPlan = {
  id: string;
  week_start: string;
  generated_from: Record<string, unknown>;
  items: PrepItem[];
  shopping: ShoppingItem[];
  total_price: number;
};

/* Chaves de agente */
export type AgentKey = {
  id: string;
  name: string;
  scopes: string[];
  rate_limit: number;
  last_used_at: string | null;
  revoked_at: string | null;
  created_at: string;
  key?: string; // só na criação, uma vez
};
