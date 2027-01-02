<script lang="ts">
  // whether the open list of a search box is empty
  export let isShown: boolean = false;
</script>

<!-- the live region stays in the DOM so that changes of its content are announced -->
<div role="status" class="absolute top-full left-0 w-full z-50">
  {#if isShown}
    <!-- a press on the message leaves the focus in the input, like one in the list -->
    <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
    <p
      on:mousedown|preventDefault
      class="mt-1 bg-white border border-gray-200 rounded-b-lg shadow-lg px-4 py-2 text-base text-gray-700"
    >
      Keine Treffer
    </p>
  {/if}
</div>
