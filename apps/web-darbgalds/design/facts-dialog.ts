import styles from "./facts-dialog.module.css";

/** The "Rekvizīti" dialog's class names, on top of the site's dialog styles. */
export const classes: Record<string, string> = {
  ...styles,
  dialog: `dialog ${styles.dialog}`,
  title: "dialog-title",
};
