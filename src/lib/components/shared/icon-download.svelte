<script lang="ts">
  import { asset } from "$app/paths";

  export let width = "18";
  export let height = "18";
  export let stroke = "rgb(0 0 0 / 0.7)";
</script>

<img
  src={asset("companystylesheet/icons/download.svg")}
  alt="Exportieren"
  {width}
  {height}
  style="stroke: {stroke}"
/>
