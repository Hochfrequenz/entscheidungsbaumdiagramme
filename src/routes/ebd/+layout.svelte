<script lang="ts">
  import "$src/app.scss";

  import { Footer, FooterTools } from "#lib/components/index.ts";
</script>

<div class="flex flex-col max-xl:flex-1 xl:h-full">
  <div class="flex-1 flex flex-col xl:overflow-hidden">
    <slot />
  </div>
  <FooterTools />
  <Footer />
</div>
