import type { FormEvent } from "react";
import { Icon } from "../../components/shared/Icon";
import type { MerchantCategory } from "../../types/bank";

export function AddPayeeDrawer({
  name,
  category,
  locked,
  onNameChange,
  onCategoryChange,
  onSubmit,
  onClose,
}: {
  name: string;
  category: MerchantCategory;
  locked: boolean;
  onNameChange: (val: string) => void;
  onCategoryChange: (val: MerchantCategory) => void;
  onSubmit: (event: FormEvent) => void;
  onClose: () => void;
}) {
  return (
    <form className="wb-add-payee" onSubmit={onSubmit}>
      <div className="wb-add-payee-head">
        <h3>Add a fictional payee</h3>
        <button
          type="button"
          className="al-btn al-btn-ghost al-btn-sm"
          onClick={onClose}
          aria-label="Close add payee form"
        >
          <Icon name="x" size={14} />
        </button>
      </div>
      <div className="wb-add-payee-grid">
        <div className="wb-field">
          <label htmlFor="new-payee">Display name</label>
          <input
            id="new-payee"
            className="wb-input"
            required
            minLength={2}
            maxLength={60}
            placeholder="e.g. Horizon Cloud"
            value={name}
            onChange={(e) => onNameChange(e.target.value)}
            disabled={locked}
          />
        </div>
        <div className="wb-field">
          <label htmlFor="category">Category</label>
          <select
            id="category"
            className="wb-select"
            value={category}
            onChange={(e) =>
              onCategoryChange(e.target.value as MerchantCategory)
            }
            disabled={locked}
          >
            <option value="services">Services</option>
            <option value="utilities">Utilities</option>
            <option value="personal">Personal</option>
          </select>
        </div>
      </div>
      <div>
        <button
          type="submit"
          className="al-btn al-btn-secondary al-btn-sm"
          disabled={locked || name.trim().length < 2}
        >
          Save payee
        </button>
      </div>
    </form>
  );
}
