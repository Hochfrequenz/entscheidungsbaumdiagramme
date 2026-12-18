<script>
  import { asset } from "$app/paths";

  export let width = 160;
</script>

<img
  class="me-5"
  style:width="{width}px"
  {width}
  src={asset("companystylesheet/logo_weiss.svg")}
  alt="Hochfrequenz-Logo"
/>
