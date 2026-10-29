import HintBox from '../../../components/HintBox';
export default function MenuHintBox() {
  return (
    <HintBox
      title="Need a Recipe First?"
      link={{ href: '/menu/recipe-editor', label: 'Open Recipe Editor' }}
    >
      Create the recipes your kitchen uses, then link them to a sellable menu item.
    </HintBox>
  );
}
