<template>
  <div class="timediff">
    <div class="timediff-summary">
      <span v-if="page && page.timestamp">
        <span class="strong">{{ $_('Page captured') }}:</span>
        {{ formatTimestamp(page.timestamp) }}
      </span>
      <span v-if="maxBackward !== null" class="ml-3">
        <span class="strong">{{ $_('Max before') }}:</span>
        {{ formatDiff(maxBackward) }}
      </span>
      <span v-if="maxForward !== null" class="ml-3">
        <span class="strong">{{ $_('Max after') }}:</span>
        {{ formatDiff(maxForward) }}
      </span>
      <span class="ml-3">{{ $_('{count} resources', {count: resources.length}) }}</span>
      <button
        class="btn btn-sm btn-outline-dark ml-3"
        @click="refresh"
        :title="$_('Refresh resource list')">
        <i class="fas fa-sync-alt"></i>
      </button>
    </div>

    <p class="timediff-empty" v-if="loading">{{ $_('Loading...') }}</p>

    <p class="timediff-empty" v-else-if="!available">
      {{ $_('Resource timestamps are not available for this page.') }}
    </p>

    <table class="table table-sm table-hover timediff-table" v-if="!loading && available && resources.length">
      <thead>
        <tr>
          <th scope="col">{{ $_('Time difference') }}</th>
          <th scope="col">{{ $_('Captured') }}</th>
          <th scope="col">{{ $_('Content-Type') }}</th>
          <th scope="col">{{ $_('Status') }}</th>
          <th scope="col">{{ $_('Resource URL') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="res in resources" :key="res.replayUrl">
          <td class="timediff-diff" :class="diffClass(res.diff)">
            {{ res.diff !== null ? formatDiff(res.diff) : (res.notArchived ? $_('not archived') : $_('unknown')) }}
          </td>
          <td class="timediff-ts">{{ res.timestamp ? formatTimestamp(res.timestamp) : $_('unknown') }}</td>
          <td class="timediff-mime">{{ res.mime || "" }}</td>
          <td>{{ res.status || "" }}</td>
          <td class="timediff-url">
            <a :href="res.replayUrl" target="_blank" rel="noopener" :title="res.url">{{ res.url }}</a>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<script>
import { collectResources, computeTimeDiffs, fillTimings, formatTimeDiff, formatTimestamp } from "../timediff.js";

export default {
  name: "TimediffPanel",
  data: function() {
    return {
      available: true,
      loading: false,
      refreshToken: 0,
      page: null,
      resources: [],
      maxBackward: null,
      maxForward: null,
    };
  },
  mounted: function() {
    this.refresh();
  },
  methods: {
    async refresh() {
      const iframe = window.frames.replay_iframe;
      const win = iframe ? iframe.contentWindow : null;
      if (!win) {
        this.available = false;
        return;
      }
      const token = ++this.refreshToken;
      const collected = collectResources(win);

      // HEAD requests are only needed when the browser does not expose serverTiming
      const all = (collected.page ? [collected.page] : []).concat(collected.resources);
      if (all.some((res) => res.needsLookup)) {
        this.loading = true;
        await fillTimings(all);
        if (token !== this.refreshToken) {
          return; // superseded by a newer refresh
        }
        this.loading = false;
      }

      const result = computeTimeDiffs(collected);
      this.available = !!result.page || result.resources.length > 0;
      this.page = result.page;
      this.resources = result.resources;
      this.maxBackward = result.maxBackward;
      this.maxForward = result.maxForward;
    },
    formatDiff(seconds) {
      return formatTimeDiff(seconds, (id, vars) => this.$_(id, vars));
    },
    formatTimestamp(ts) {
      return formatTimestamp(ts);
    },
    diffClass(diff) {
      if (diff === null) return "timediff-unknown";
      if (diff < 0) return "timediff-before";
      if (diff > 0) return "timediff-after";
      return "timediff-same";
    }
  }
};
</script>

<style>
  .timediff {
    padding: 0.5rem 1rem;
    font-size: 0.875rem;
  }
  .timediff-summary {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    margin-bottom: 0.5rem;
  }
  .timediff-table {
    margin-bottom: 0;
  }
  .timediff-table td.timediff-diff,
  .timediff-table td.timediff-ts,
  .timediff-table td.timediff-mime {
    white-space: nowrap;
  }
  .timediff-table td.timediff-url {
    word-break: break-all;
  }
  .timediff-before {
    color: #0e6e7e;
  }
  .timediff-after {
    color: #a4161a;
  }
  .timediff-unknown {
    color: #6c757d;
    font-style: italic;
  }
</style>
