<!-- Test fixture: the header with the real MCP panel in its menu and the diagram's key listener. -->
<script lang="ts">
  import SvgContainer from "#lib/components/features/svg-container.svelte";
  import Header from "#lib/components/shared/header.svelte";
  import McpPanel from "#lib/components/shared/mcp-panel.svelte";

  // which of the two is mounted first, so that no order of listener registration is relied on
  export let diagramFirst = false;
  export let onHighlight: (selected: string) => void;

  let selectedGroup = "A01";
  const noop = () => {};
  $: onHighlight(selectedGroup);
</script>

{#if diagramFirst}
  <SvgContainer bind:selectedGroup />
{/if}
<Header
  selectedFormatVersion="FV2610"
  onFormatVersionSelect={noop}
  onEbdSelect={noop}
  onRoleSelect={noop}
  onChapterSelect={noop}
  onSectionSelect={noop}
>
  <McpPanel slot="actions" />
</Header>
{#if !diagramFirst}
  <SvgContainer bind:selectedGroup />
{/if}
