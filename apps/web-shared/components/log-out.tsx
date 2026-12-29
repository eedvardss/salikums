import styles from "./log-out.module.css";

/** Ends the visitor's session. Only on a server with the login page (login/) in front of the site. */
export default function LogOut() {
  if (!process.env.SITE_HAS_LOGIN) return null;
  return (
    <form method="post" action="/logout" className={styles.form}>
      <button type="submit">Iziet</button>
    </form>
  );
}
