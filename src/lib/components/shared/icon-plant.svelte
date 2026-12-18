<script lang="ts">
  import { asset } from "$app/paths";

  export let width = "34";
  export let height = "34";
  export let stroke = "rgb(0 0 0 / 0.7)";
</script>

<img
  src={asset("companystylesheet/icons/growing_plant.svg")}
  alt="Pflanze"
  {width}
  {height}
  style="stroke: {stroke}"
/>
