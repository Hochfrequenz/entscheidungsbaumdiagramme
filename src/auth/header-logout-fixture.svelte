<!-- Test fixture: the logout button where the /ebd page puts it, in the header's menu. -->
<script lang="ts">
  import AuthButton from "#lib/components/shared/auth-button.svelte";
  import Header from "#lib/components/shared/header.svelte";

  const noop = () => {};
</script>

<Header
  onFormatVersionSelect={noop}
  onEbdSelect={noop}
  onRoleSelect={noop}
  onChapterSelect={noop}
  onSectionSelect={noop}
>
  <AuthButton slot="actions" />
</Header>
