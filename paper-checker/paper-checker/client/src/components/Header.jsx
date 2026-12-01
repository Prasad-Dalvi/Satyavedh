import { NavLink } from "react-router-dom";

function Header() {
  return (
    <header className="header">
      <div className="header-inner">
        <span className="brand">Paper Checker</span>
        <nav className="nav">
          <NavLink to="/" end>Check a paper</NavLink>
          <NavLink to="/history">Past reports</NavLink>
        </nav>
      </div>
    </header>
  );
}

export default Header;
