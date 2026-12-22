<script lang="ts">
  import { asset } from "$app/paths";

  export let width = "16";
  export let height = "16";
  export let stroke = "rgb(0 0 0 / 0.7)";
</script>

<img
  src={asset("companystylesheet/icons/herz.svg")}
  alt="Herz"
  {width}
  {height}
  style="stroke: {stroke}"
/>
