import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api/client";
import type { RecommendationDetail, RecommendationView } from "../api/types";
import { MaintenancePage } from "../pages/Maintenance";
import { MACHINES } from "./fixtures";

vi.mock("../api/client", () => ({
  ApiError: class ApiError extends Error {
    status: number;
    constructor(status: number, body: { message?: string } | null) {
      super(body?.message ?? `Request failed with status ${status}`);
      this.status = status;
    }
  },
  api: {
    machines: vi.fn(),
    recommendationCounts: vi.fn(),
    recommendations: vi.fn(),
    recommendation: vi.fn(),
    generateRecommendation: vi.fn(),
    markRecommendationUnderReview: vi.fn(),
    approveRecommendation: vi.fn(),
    rejectRecommendation: vi.fn(),
  },
}));

const mocked = vi.mocked(api);

const VIEW: RecommendationView = {
  recommendation_id: "rec-1",
  machine_id: "MCH-001",
  category: "REVIEW_FAILURE_PREDICTION",
  title: "Review positive failure prediction",
  description: "MCH-001: p=0.9000 > threshold 0.2899.",
  proposed_action: "Review the failure-model inputs and confirm with an operator.",
  priority: "MEDIUM",
  rule_id: "R005",
  rule_version: "1.0",
  status: "PROPOSED",
  approval_status: "PENDING",
  reviewer: null,
  review_comment: null,
  reviewed_at: null,
  superseded_by: null,
  explanation_source: "UNAVAILABLE",
  explanation: null,
  model_versions: { failure_model: "1.0.0", anomaly_model: "1.0.0", rule_version: "1.0" },
  generated_at: "2026-12-10T10:00:00Z",
};

const DETAIL: RecommendationDetail = {
  ...VIEW,
  evidence_snapshot: {
    machine: { machine_id: "MCH-001", equipment_type: "Industrial Motor" },
    readings: { count: 12, last_at: "2026-12-10T09:59:00Z", latest: null },
    failure_prediction: {
      failure_probability: 0.9,
      decision_threshold: 0.2899,
      prediction: 1,
      model_version: "1.0.0",
      note: "model prediction, not a confirmed failure",
    },
    anomaly: {
      anomaly_score: -0.12,
      score_type: "decision_function",
      severity: "WARNING",
      affected_parameters: ["vibration_mm_s"],
      model_version: "1.0.0",
      note: "anomaly score is not a failure probability",
    },
    documents: [
      { chunk_id: "doc1:0", document_name: "motor_manual.pdf", page_number: 12, section: "Bearings", excerpt: "Inspect bearings every 500 hours." },
    ],
    missing: [],
    trends: { tool_wear_min: { direction: "RISING", percent_change: 12.5, samples: 12 } },
  },
};

const COUNTS = { total: 1, pending_review: 1, approved: 0, rejected: 0, expired_or_superseded: 0 };

beforeEach(() => {
  vi.clearAllMocks();
  mocked.machines.mockResolvedValue(MACHINES);
  mocked.recommendationCounts.mockResolvedValue(COUNTS);
  mocked.recommendations.mockResolvedValue({ items: [VIEW], total: 1 });
  mocked.recommendation.mockResolvedValue(DETAIL);
  mocked.generateRecommendation.mockResolvedValue({ recommendation: VIEW, created: true });
  mocked.markRecommendationUnderReview.mockResolvedValue({ ...VIEW, status: "UNDER_REVIEW" });
  mocked.approveRecommendation.mockResolvedValue({ ...VIEW, status: "ACCEPTED", approval_status: "APPROVED" });
  mocked.rejectRecommendation.mockResolvedValue({ ...VIEW, status: "REJECTED", approval_status: "REJECTED" });
});

function renderPage() {
  return render(
    <MemoryRouter>
      <MaintenancePage />
    </MemoryRouter>,
  );
}

async function openDetail() {
  const user = userEvent.setup();
  renderPage();
  await user.click(await screen.findByText("Review positive failure prediction"));
  await screen.findByText("Failure prediction evidence");
  return user;
}

describe("maintenance recommendation center", () => {
  it("lists recommendations with status badges", async () => {
    renderPage();
    expect(await screen.findByText("Review positive failure prediction")).toBeInTheDocument();
    expect(screen.getAllByText("PENDING").length).toBeGreaterThan(0);
  });

  it("shows real counts from the API", async () => {
    mocked.recommendationCounts.mockResolvedValue({ ...COUNTS, total: 7, approved: 3 });
    renderPage();
    const totalCard = (await screen.findByText("Total")).closest(".card-surface");
    expect(totalCard).toHaveTextContent("Total");
    expect(totalCard).toHaveTextContent("7");
  });

  it("renders the evidence snapshot for the selected recommendation", async () => {
    await openDetail();
    expect(await screen.findByText("0.9")).toBeInTheDocument();
    expect(screen.getByText(/p\.12 · Bearings/)).toBeInTheDocument();
    expect(screen.getByText(/tool_wear_min: RISING/)).toBeInTheDocument();
    expect(screen.getByText(/Explanation unavailable/)).toBeInTheDocument();
  });

  it("approves only after the reviewer enters an identifier", async () => {
    const user = await openDetail();
    await user.click(screen.getByRole("button", { name: /Approve/ }));
    expect(mocked.approveRecommendation).not.toHaveBeenCalled();
    expect(screen.getByText("Enter your operator identifier before acting.")).toBeInTheDocument();
    await user.type(screen.getByPlaceholderText(/operator identifier/), "operator-9");
    await user.type(screen.getByPlaceholderText(/Review comment/), "checked bearings");
    await user.click(screen.getByRole("button", { name: /Approve/ }));
    await waitFor(() =>
      expect(mocked.approveRecommendation).toHaveBeenCalledWith("rec-1", "operator-9", "checked bearings"),
    );
  });

  it("rejects with a comment", async () => {
    const user = await openDetail();
    await user.type(screen.getByPlaceholderText(/operator identifier/), "operator-9");
    await user.click(screen.getByRole("button", { name: /Reject/ }));
    await waitFor(() => expect(mocked.rejectRecommendation).toHaveBeenCalledWith("rec-1", "operator-9", undefined));
  });

  it("moves a proposed recommendation under review", async () => {
    const user = await openDetail();
    await user.type(screen.getByPlaceholderText(/operator identifier/), "operator-2");
    await user.click(screen.getByRole("button", { name: /Mark under review/ }));
    await waitFor(() => expect(mocked.markRecommendationUnderReview).toHaveBeenCalledWith("rec-1", "operator-2"));
  });

  it("shows an already-decided recommendation without action buttons", async () => {
    mocked.recommendation.mockResolvedValue({
      ...DETAIL,
      status: "ACCEPTED",
      approval_status: "APPROVED",
      reviewer: "operator-1",
      reviewed_at: "2026-12-10T11:00:00Z",
      review_comment: "verified",
    });
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByText("Review positive failure prediction"));
    expect(await screen.findByText(/APPROVED by operator-1/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Approve/ })).not.toBeInTheDocument();
  });

  it("shows an API error state", async () => {
    mocked.recommendations.mockRejectedValue(
      new ApiError(503, { error: "service_unavailable", message: "Recommendation engine offline", request_id: "r1" }),
    );
    renderPage();
    expect(await screen.findByText("Recommendation engine offline")).toBeInTheDocument();
  });

  it("shows an empty state when no recommendations exist", async () => {
    mocked.recommendations.mockResolvedValue({ items: [], total: 0 });
    renderPage();
    expect(await screen.findByText("No recommendations")).toBeInTheDocument();
  });

  it("generates a recommendation for the selected machine", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole("button", { name: /Generate/ }));
    await waitFor(() => expect(mocked.generateRecommendation).toHaveBeenCalledWith("MCH-001"));
    expect(await screen.findByText(/New recommendation for MCH-001/)).toBeInTheDocument();
  });
});
