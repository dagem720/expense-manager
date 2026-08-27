export interface User {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  date_joined: string;
}

export interface Category {
  id: number;
  name: string;
  is_default: boolean;
}

export interface Expense {
  id: number;
  amount: string;
  currency: string;
  date: string;
  description: string;
  category: number;
  category_name: string;
  created_at: string;
  updated_at: string;
}

export interface PaginatedResult<T> {
  results: T[];
  count: number;
  limit: number;
  offset: number;
}

export interface CategorySummary {
  category_id: number;
  category_name: string;
  total: string;
  count: number;
}

export interface FrequentCategory {
  category_id: number;
  category_name: string;
  count: number;
}

export interface CurrencySummary {
  currency: string;
  total: string;
  count: number;
}

export interface CategoryByCurrency {
  currency: string;
  category_id: number;
  category_name: string;
  total: string;
}

export interface BiggestExpense {
  currency: string;
  id: number;
  amount: string;
  description: string;
  category_name: string;
  date: string;
}

export type TrendGranularity = "daily" | "weekly" | "monthly";

export interface TrendPoint {
  period: string;
  period_end: string;
  total: string;
}

export interface DashboardStats {
  base_currency: string;
  expense_count: number;
  by_category: CategorySummary[];
  by_currency: CurrencySummary[];
  monthly_by_currency: CurrencySummary[];
  weekly_by_currency: CurrencySummary[];
  top_category_by_currency: CategoryByCurrency[];
  frequent_category: FrequentCategory | null;
  biggest_expense_by_currency: BiggestExpense[];
  trend: { granularity: TrendGranularity; points: TrendPoint[] };
}

export interface DashboardFilters {
  category?: number;
  currency?: string;
  date_from?: string;
  date_to?: string;
  granularity: TrendGranularity;
}

export interface ApiFieldErrors {
  [field: string]: string[] | ApiFieldErrors;
}

export interface ApiErrorShape {
  code: string;
  message: string;
  details: ApiFieldErrors | null;
}
