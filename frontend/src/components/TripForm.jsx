import { ArrowUpDown, CalendarClock, MapPin, Navigation, Scale, Search } from "lucide-react";

export default function TripForm({
  formValues,
  onChange,
  onSwap,
  onSubmit,
  isLoading,
  checkpointIntervals = [10, 25, 50],
}) {
  const handleField = (field) => (event) => {
    onChange(field, event.target.value);
  };

  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <div>
        <div className="mb-1.5 flex items-center justify-between">
          <label
            htmlFor="origin-input"
            className="text-xs font-semibold uppercase tracking-wider text-slate-300"
          >
            Origin
          </label>
          <button
            type="button"
            onClick={onSwap}
            disabled={isLoading}
            className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-sky-300 transition hover:bg-slate-800 hover:text-sky-200 disabled:opacity-50"
            title="Swap origin and destination"
          >
            <ArrowUpDown className="h-3 w-3" />
            Swap
          </button>
        </div>
        <div className="relative">
          <MapPin className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-emerald-400" />
          <input
            id="origin-input"
            type="text"
            required
            value={formValues.origin}
            onChange={handleField("origin")}
            placeholder="e.g. Chicago, IL"
            className="w-full rounded-lg border border-slate-700 bg-slate-900 py-2.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 transition focus:border-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/25"
          />
        </div>
      </div>

      <div>
        <label
          htmlFor="destination-input"
          className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-300"
        >
          Destination
        </label>
        <div className="relative">
          <Navigation className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-rose-400" />
          <input
            id="destination-input"
            type="text"
            required
            value={formValues.destination}
            onChange={handleField("destination")}
            placeholder="e.g. Denver, CO"
            className="w-full rounded-lg border border-slate-700 bg-slate-900 py-2.5 pl-9 pr-3 text-sm text-white placeholder-slate-500 transition focus:border-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/25"
          />
        </div>
      </div>

      <div>
        <label
          htmlFor="departure-input"
          className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-300"
        >
          Departure Date &amp; Time
        </label>
        <div className="relative">
          <CalendarClock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            id="departure-input"
            type="datetime-local"
            required
            value={formValues.departureTime}
            onChange={handleField("departureTime")}
            className="w-full rounded-lg border border-slate-700 bg-slate-900 py-2.5 pl-9 pr-3 text-sm text-white transition focus:border-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/25 [color-scheme:dark]"
          />
        </div>
      </div>

      <div>
        <div className="mb-1.5 flex items-center justify-between">
          <label
            htmlFor="load-weight-input"
            className="text-xs font-semibold uppercase tracking-wider text-slate-300"
          >
            Truck Load Weight (lb)
          </label>
          <span className="text-[11px] text-slate-400">0 – 80,000+ lb</span>
        </div>
        <div className="relative">
          <Scale className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            id="load-weight-input"
            type="number"
            min="0"
            max="200000"
            step="500"
            required
            value={formValues.loadWeightLb}
            onChange={handleField("loadWeightLb")}
            placeholder="35000"
            className="w-full rounded-lg border border-slate-700 bg-slate-900 py-2.5 pl-9 pr-12 text-sm text-white placeholder-slate-500 transition focus:border-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-400/25"
          />
          <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs font-medium text-slate-400">
            lb
          </span>
        </div>
      </div>

      <div>
        <span className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-300">
          Checkpoint Interval
        </span>
        <div className="grid grid-cols-3 gap-2">
          {checkpointIntervals.map((interval) => {
            const active = Number(formValues.checkpointInterval) === Number(interval);
            return (
              <button
                key={interval}
                type="button"
                onClick={() => onChange("checkpointInterval", interval)}
                className={`rounded-lg border px-2.5 py-2 text-xs font-semibold transition ${
                  active
                    ? "border-sky-400 bg-sky-500/20 text-sky-200 shadow-sm"
                    : "border-slate-700 bg-slate-900 text-slate-300 hover:border-slate-600 hover:bg-slate-800"
                }`}
              >
                {interval} mi
              </button>
            );
          })}
        </div>
      </div>

      <button
        type="submit"
        disabled={isLoading}
        className="flex w-full items-center justify-center gap-2 rounded-lg bg-sky-500 px-4 py-2.5 text-sm font-semibold text-slate-950 shadow-sm transition hover:bg-sky-400 focus:outline-none focus:ring-2 focus:ring-sky-300 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {isLoading ? (
          <>
            <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-950 border-t-transparent" />
            Analyzing Routes...
          </>
        ) : (
          <>
            <Search className="h-4 w-4" />
            Analyze Routes
          </>
        )}
      </button>
    </form>
  );
}
