<script lang="ts">
  export let isDisabled: boolean = false; // controls whether the role filter is disabled (depending on state of <FormatVersionSelect />)
  export let formatVersion: string = ""; // currently selected format version that determines available roles
  export let roles: Record<string, string[]> = {}; // maps format versions to their available roles for EBD filtering
  export let selected: string[] = []; // the applied roles, held by the page
  export let onSelect: (selectedRoles: string[]) => void;

  let selectElement: HTMLSelectElement;

  $: availableRoles = formatVersion ? roles[formatVersion] || [] : [];
  $: isExhausted =
    availableRoles.length > 0 &&
    availableRoles.every((option) => selected.includes(option));

  function handleSelect(event: Event) {
    const select = event.target as HTMLSelectElement;
    const role = select.value;
    if (role && !selected.includes(role)) {
      onSelect([...selected, role]);
    }
    select.value = "";
  }

  function removeRole(role: string) {
    onSelect(selected.filter((r) => r !== role));
  }

  // visual indicator that all roles are selected and no EBDs are filtered (by role)
  function removePlaceholderChip() {
    onSelect([]);
  }
</script>

<div class="flex flex-col items-start mt-2 w-full relative">
  <div class="w-full">
    <label
      for="role-select"
      class="absolute top-0.5 left-3 -translate-y-1/2 text-xs text-slate-500 bg-white px-1 rounded z-10"
    >
      Filter: prüfende Rollen
    </label>

    <div
      class="border-2 border-white rounded-lg bg-primary p-3 flex flex-wrap items-center gap-x-2 gap-y-4 overflow-x-auto whitespace-nowrap"
    >
      {#if selected.length === 0}
        <button
          type="button"
          class="inline-flex min-w-0 max-w-full items-center whitespace-normal text-left [overflow-wrap:anywhere] border-2 border-tint rounded-3xl px-3 py-1 text-sm text-white disabled:opacity-25 max-xl:relative max-xl:before:absolute max-xl:before:inset-x-0 max-xl:before:-inset-y-1.5"
          on:click={removePlaceholderChip}
          disabled={isDisabled}
        >
          alle
          <svg
            class="w-4 h-4 ml-1 shrink-0"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
          >
            <path d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      {:else}
        {#each selected as role}
          <button
            type="button"
            class="inline-flex min-w-0 max-w-full items-center whitespace-normal text-left [overflow-wrap:anywhere] border-2 border-tint rounded-3xl px-3 py-1 text-sm text-white max-xl:relative max-xl:before:absolute max-xl:before:inset-x-0 max-xl:before:-inset-y-1.5"
            on:click={() => removeRole(role)}
            disabled={isDisabled}
          >
            {role}
            <svg
              class="w-4 h-4 ml-1 shrink-0"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
            >
              <path d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        {/each}
      {/if}

      <select
        id="role-select"
        bind:this={selectElement}
        on:change={handleSelect}
        disabled={isDisabled}
        class="flex-1 {isExhausted
          ? 'min-w-8'
          : 'min-w-[120px]'} bg-transparent text-white disabled:text-black/25 cursor-pointer disabled:cursor-not-allowed appearance-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black/70 max-xl:h-10 max-xl:-my-2"
      >
        <option value="" class="hidden"> </option>
        {#each availableRoles as role}
          {#if !selected.includes(role)}
            <option value={role} class="bg-primary">{role}</option>
          {/if}
        {/each}
      </select>
    </div>
  </div>
</div>
